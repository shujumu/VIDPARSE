from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import asynccontextmanager
import ipaddress
from pathlib import Path
from urllib.parse import urlsplit
import uuid

from fastapi import FastAPI, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field
from starlette.requests import Request

from app.config import Settings, find_ffmpeg
from app.domain import JobStatus, Platform
from app.douyin_cookies import CookieFileError, DouyinCookieStore, MAX_COOKIE_BYTES
from app.extractor import YtDlpExtractor
from app.job_store import JobRecord, JobStore
from app.storage import Storage
from app.task_runner import TaskRunner
from app.transcription import WhisperTranscriber
from app.url_parser import InputError, parse_input


APP_DIR = Path(__file__).parent


class InlineExecutor:
    def submit(self, function, *args):
        future = Future()
        try:
            future.set_result(function(*args))
        except Exception as exc:
            future.set_exception(exc)
        return future


class CreateJobRequest(BaseModel):
    input_text: str = Field(min_length=1, max_length=4096)


class DownloadJobRequest(BaseModel):
    quality: str = Field(pattern=r"^(best|[1-9][0-9]{1,4})$")


def job_payload(job: JobRecord) -> dict[str, object]:
    return {
        "id": job.id,
        "platform": job.platform.value,
        "status": job.status.value,
        "title": job.title,
        "author": job.author,
        "duration": job.duration,
        "description": job.description,
        "tags": job.tags,
        "qualities": job.qualities,
        "selected_quality": job.selected_quality,
        "error_code": job.error_code,
        "error_message": job.error_message,
        "video_url": f"/api/jobs/{job.id}/video" if job.video_filename else None,
        "audio_url": f"/api/jobs/{job.id}/audio" if job.audio_filename else None,
        "cover_url": f"/api/jobs/{job.id}/cover" if job.cover_filename else None,
        "transcript": job.transcript,
        "transcript_url": (
            f"/api/jobs/{job.id}/transcript"
            if job.transcript_filename
            else None
        ),
        "transcript_segments": job.transcript_segments,
        "srt_url": f"/api/jobs/{job.id}/srt" if job.srt_filename else None,
        "audio_error": job.audio_error,
        "transcription_error": job.transcription_error,
        "created_at": job.created_at,
    }


def create_app(
    settings: Settings | None = None, run_jobs_inline: bool = False
) -> FastAPI:
    settings = settings or Settings.from_env()
    store = JobStore(settings.db_path)
    storage = Storage(settings.artifacts_dir)
    ffmpeg_path = find_ffmpeg(settings.ffmpeg_path)
    cookie_store = DouyinCookieStore(settings.managed_douyin_cookies_file)
    effective_cookie_file = settings.cookies_file
    cookie_platform = None
    if effective_cookie_file is None and cookie_store.configured:
        effective_cookie_file = cookie_store.path
        cookie_platform = Platform.DOUYIN
    extractor = YtDlpExtractor(
        ffmpeg_path,
        effective_cookie_file,
        cookie_platform=cookie_platform,
    )
    transcriber = WhisperTranscriber(
        settings.whisper_model_dir, settings.whisper_model_name
    )
    executor = (
        InlineExecutor()
        if run_jobs_inline
        else ThreadPoolExecutor(max_workers=settings.max_workers)
    )
    runner = TaskRunner(store, storage, extractor, executor, transcriber)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        store.initialize()
        expired_job_ids = store.list_expired(settings.job_ttl_hours)
        for job_id in expired_job_ids:
            storage.delete_job(job_id)
        store.delete_many(expired_job_ids)
        yield
        if isinstance(executor, ThreadPoolExecutor):
            executor.shutdown(wait=True, cancel_futures=False)

    app = FastAPI(title="视频素材解析", lifespan=lifespan)
    app.state.store = store
    app.state.storage = storage
    app.state.runner = runner
    app.state.cookie_store = cookie_store
    app.state.explicit_cookie_file = settings.cookies_file
    app.state.ffmpeg_available = ffmpeg_path is not None
    templates = Jinja2Templates(directory=APP_DIR / "templates")
    app.mount(
        "/static",
        StaticFiles(directory=APP_DIR / "static", check_dir=False),
        name="static",
    )

    @app.get("/", response_class=HTMLResponse)
    async def index(request: Request):
        return templates.TemplateResponse(request=request, name="index.html")

    @app.get("/health")
    async def health():
        return {
            "status": "ok",
            "ffmpeg_available": app.state.ffmpeg_available,
            "transcription_available": transcriber.is_available(),
        }

    @app.get("/api/settings/douyin-cookies")
    async def douyin_cookie_status():
        return {
            "configured": bool(
                settings.cookies_file or app.state.cookie_store.configured
            ),
            "editable": settings.cookies_file is None,
        }

    def require_local_cookie_request(request: Request) -> None:
        client_host = request.client.host if request.client else ""
        try:
            is_loopback = ipaddress.ip_address(client_host).is_loopback
        except ValueError:
            is_loopback = False
        origin = request.headers.get("origin")
        if origin:
            origin_host = urlsplit(origin).netloc.lower()
            request_host = request.headers.get("host", "").lower()
            if origin_host != request_host:
                is_loopback = False
        if (
            not is_loopback
            or request.headers.get("sec-fetch-site") == "cross-site"
            or request.headers.get("x-vidparse-request") != "local-ui"
        ):
            raise HTTPException(status_code=403, detail="仅允许本机界面管理 Cookie")

    def reject_explicit_cookie_management() -> None:
        if settings.cookies_file is not None:
            raise HTTPException(
                status_code=409,
                detail="Cookie 由 APP_COOKIES_FILE 管理，请在启动配置中修改",
            )

    @app.post("/api/settings/douyin-cookies")
    async def import_douyin_cookies(request: Request, file: UploadFile):
        require_local_cookie_request(request)
        reject_explicit_cookie_management()
        payload = await file.read(MAX_COOKIE_BYTES + 1)
        await file.close()
        try:
            app.state.cookie_store.replace(payload)
        except CookieFileError as exc:
            status = 413 if exc.code == "COOKIE_FILE_TOO_LARGE" else 422
            raise HTTPException(status_code=status, detail=str(exc)) from exc
        app.state.runner.extractor.set_cookie_file(
            app.state.cookie_store.path, Platform.DOUYIN
        )
        return {"configured": True}

    @app.delete("/api/settings/douyin-cookies", status_code=204)
    async def delete_douyin_cookies(request: Request):
        require_local_cookie_request(request)
        reject_explicit_cookie_management()
        app.state.cookie_store.delete()
        app.state.runner.extractor.set_cookie_file(None)
        return Response(status_code=204)

    @app.post("/api/jobs", status_code=202)
    async def create_job(request: CreateJobRequest):
        try:
            parsed = parse_input(request.input_text)
        except InputError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        job_id = uuid.uuid4().hex
        job = store.create(job_id, parsed.url, parsed.platform)
        runner.submit_probe(job_id, parsed)
        return job_payload(store.get(job_id) or job)

    @app.get("/api/jobs")
    async def list_jobs():
        return [job_payload(job) for job in store.list_recent()]

    @app.post("/api/jobs/{job_id}/download", status_code=202)
    async def start_download(job_id: str, request: DownloadJobRequest):
        job = store.get(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="任务不存在")
        if job.status is not JobStatus.READY:
            raise HTTPException(status_code=409, detail="任务当前不能开始下载")

        allowed = {str(value) for value in job.qualities} or {"best"}
        if request.quality not in allowed:
            raise HTTPException(status_code=422, detail="所选清晰度不可用")
        if not store.claim_download(job_id, request.quality):
            raise HTTPException(status_code=409, detail="下载任务已经开始")

        runner.submit_download(job_id, job.source_url, request.quality)
        current = store.get(job_id)
        assert current is not None
        return job_payload(current)

    def get_processable_job(job_id: str) -> JobRecord:
        job = store.get(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="任务不存在")
        if job.status not in {JobStatus.READY, JobStatus.COMPLETED}:
            raise HTTPException(status_code=409, detail="任务当前不能处理")
        return job

    @app.post("/api/jobs/{job_id}/audio", status_code=202)
    async def start_audio(job_id: str):
        job = get_processable_job(job_id)
        if not store.claim_action(job_id, JobStatus.PROCESSING_AUDIO):
            raise HTTPException(status_code=409, detail="音频任务已经开始")
        store.update(job_id, audio_error=None)
        runner.submit_audio(job_id, job.source_url)
        current = store.get(job_id)
        assert current is not None
        return job_payload(current)

    @app.post("/api/jobs/{job_id}/transcribe", status_code=202)
    async def start_transcription(job_id: str):
        job = get_processable_job(job_id)
        if not store.claim_action(job_id, JobStatus.TRANSCRIBING):
            raise HTTPException(status_code=409, detail="文案任务已经开始")
        store.update(job_id, transcription_error=None)
        runner.submit_transcription(job_id, job.source_url)
        current = store.get(job_id)
        assert current is not None
        return job_payload(current)

    @app.post("/api/uploads", status_code=201)
    async def upload_video(file: UploadFile):
        original_name = file.filename or "upload.mp4"
        suffix = Path(original_name).suffix.lower()
        if suffix not in {".mp4", ".webm", ".mov", ".mkv"}:
            raise HTTPException(status_code=415, detail="仅支持常见视频文件")

        job_id = uuid.uuid4().hex
        store.create(job_id, f"upload://{original_name}", Platform.UPLOAD)
        job_dir = storage.create_job_dir(job_id)
        destination = job_dir / f"video{suffix}"
        size = 0
        try:
            with destination.open("wb") as output:
                while chunk := await file.read(1024 * 1024):
                    size += len(chunk)
                    if size > settings.max_upload_bytes:
                        raise HTTPException(
                            status_code=413, detail="上传文件超过大小限制"
                        )
                    output.write(chunk)
        except Exception:
            destination.unlink(missing_ok=True)
            raise
        finally:
            await file.close()

        store.update(
            job_id,
            status=JobStatus.COMPLETED,
            title=Path(original_name).stem,
            video_filename=destination.name,
        )
        job = store.get(job_id)
        assert job is not None
        return job_payload(job)

    @app.get("/api/jobs/{job_id}")
    async def get_job(job_id: str):
        job = store.get(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="任务不存在")
        return job_payload(job)

    @app.delete("/api/jobs/{job_id}", status_code=204)
    async def delete_job(job_id: str):
        if store.get(job_id) is None:
            raise HTTPException(status_code=404, detail="任务不存在")
        storage.delete_job(job_id)
        store.delete(job_id)
        return Response(status_code=204)

    def artifact_response(job_id: str, kind: str) -> FileResponse:
        job = store.get(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="任务不存在")
        filename = {
            "video": job.video_filename,
            "audio": job.audio_filename,
            "cover": job.cover_filename,
            "transcript": job.transcript_filename,
            "srt": job.srt_filename,
        }.get(kind)
        if not filename:
            raise HTTPException(status_code=404, detail="文件不存在")
        try:
            path = storage.resolve_artifact(job_id, filename)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="非法文件路径") from exc
        if not path.is_file():
            raise HTTPException(status_code=404, detail="文件已过期")
        return FileResponse(
            path,
            filename=path.name,
            content_disposition_type="inline",
        )

    @app.get("/api/jobs/{job_id}/video")
    async def download_video(job_id: str):
        return artifact_response(job_id, "video")

    @app.get("/api/jobs/{job_id}/cover")
    async def download_cover(job_id: str):
        return artifact_response(job_id, "cover")

    @app.get("/api/jobs/{job_id}/audio")
    async def download_audio(job_id: str):
        return artifact_response(job_id, "audio")

    @app.get("/api/jobs/{job_id}/transcript")
    async def download_transcript(job_id: str):
        return artifact_response(job_id, "transcript")

    @app.get("/api/jobs/{job_id}/srt")
    async def download_srt(job_id: str):
        return artifact_response(job_id, "srt")

    return app


app = create_app()
