import ipaddress
import mimetypes
from pathlib import Path
from urllib.parse import urlsplit
from typing import Literal

from fastapi import FastAPI, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field
from starlette.requests import Request
from starlette.concurrency import run_in_threadpool

from app.config import Settings
from app.domain import Platform
from app.douyin_cookies import CookieFileError, DouyinCookieStore, MAX_COOKIE_BYTES
from app.job_store import JobRecord
from app.service import JobError, VideoService, post_text, text_part
from app.url_parser import SITES


APP_DIR = Path(__file__).parent
# Windows can omit WebP from its system MIME registry.
mimetypes.add_type("image/webp", ".webp")


class CreateJobRequest(BaseModel):
    input_text: str = Field(min_length=1, max_length=4096)


class DownloadJobRequest(BaseModel):
    quality: str = Field(pattern=r"^(best|[1-9][0-9]{1,4})$")


def job_payload(job: JobRecord, clips: list[JobRecord] | None = None) -> dict[str, object]:
    return {
        "id": job.id,
        "platform": job.platform.value,
        "status": job.status.value,
        "title": job.title,
        "title_source": post_text(job)["title_source"],
        "author": job.author,
        "duration": job.duration,
        "description": job.description,
        "tags": job.tags,
        "qualities": job.qualities,
        "dimensions": job.dimensions,
        "entry_index": job.entry_index,
        "has_audio": job.has_audio,
        "extensions": {
            key: Path(filename).suffix
            for key, filename in (
                ("video", job.video_filename), ("audio", job.audio_filename),
                ("cover", job.cover_filename), ("transcript", job.transcript_filename),
                ("srt", job.srt_filename),
            ) if filename
        },
        "clips": [
            {
                "id": clip.id, "index": clip.entry_index, "duration": clip.duration,
                "cover_url": f"/api/jobs/{clip.id}/cover" if clip.cover_filename else None,
            }
            for clip in clips or []
        ],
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
    service = VideoService(settings, run_jobs_inline=run_jobs_inline)
    cookie_store = DouyinCookieStore(settings.managed_douyin_cookies_file)
    if settings.cookies_file is not None:
        service.runner.extractor.set_cookie_file(settings.cookies_file)
    elif cookie_store.configured:
        service.runner.extractor.set_cookie_file(cookie_store.path, Platform.DOUYIN)

    app = FastAPI(title="视频素材解析", lifespan=service.lifespan)

    @app.exception_handler(JobError)
    async def job_error(_request: Request, exc: JobError):
        return JSONResponse(status_code=exc.status, content={"detail": str(exc)})

    app.state.store = service.store
    app.state.storage = service.storage
    app.state.runner = service.runner
    app.state.cookie_store = cookie_store
    app.state.explicit_cookie_file = settings.cookies_file
    app.state.ffmpeg_available = service.ffmpeg_path is not None
    templates = Jinja2Templates(directory=APP_DIR / "templates")
    app.mount(
        "/static",
        StaticFiles(directory=APP_DIR / "static", check_dir=False),
        name="static",
    )

    @app.get("/", response_class=HTMLResponse)
    async def index(request: Request):
        hours = settings.job_ttl_hours
        return templates.TemplateResponse(
            request=request, name="index.html",
            context={
                "sites": SITES,
                "retention": f"{hours // 24} 天" if hours % 24 == 0 else f"{hours} 小时",
                "max_upload_mb": round(settings.max_upload_bytes / 1024**2, 1),
            },
        )

    @app.get("/health")
    async def health():
        return {
            "status": "ok",
            "ffmpeg_available": app.state.ffmpeg_available,
            "transcription_available": service.transcriber.is_available(),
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

    def details(job: JobRecord) -> dict[str, object]:
        return job_payload(job, service.clips(job))

    @app.post("/api/jobs", status_code=202)
    async def create_job(request: CreateJobRequest):
        return details(service.create(request.input_text))

    @app.get("/api/jobs")
    async def list_jobs(summary: bool = False):
        records = [job_payload(job) for job in service.store.list_recent()]
        if summary:
            keys = (
                "id", "platform", "status", "title", "duration", "created_at",
                "entry_index", "cover_url", "video_url", "extensions", "error_message",
            )
            return [{key: item[key] for key in keys} for item in records]
        return records

    @app.post("/api/jobs/{job_id}/retry", status_code=202)
    async def retry_job(job_id: str):
        return details(service.retry(job_id))

    @app.post("/api/jobs/{job_id}/download", status_code=202)
    async def start_download(job_id: str, request: DownloadJobRequest):
        return details(service.download(job_id, request.quality))

    @app.post("/api/jobs/{job_id}/audio", status_code=202)
    async def start_audio(job_id: str):
        return details(service.process_audio(job_id))

    @app.post("/api/jobs/{job_id}/transcribe", status_code=202)
    async def start_transcription(job_id: str):
        return details(service.process_audio(job_id, transcribe=True))

    @app.post("/api/uploads", status_code=201)
    async def upload_video(file: UploadFile):
        try:
            job = await run_in_threadpool(service.import_video, file.filename or "upload.mp4", file.file)
            return details(job)
        finally:
            await file.close()

    @app.get("/api/jobs/{job_id}")
    async def get_job(job_id: str):
        return details(service.get(job_id))

    @app.get("/api/jobs/{job_id}/text")
    async def get_post_text(job_id: str):
        return post_text(service.get(job_id))

    @app.get("/api/jobs/{job_id}/text/{part}", response_class=PlainTextResponse)
    async def download_post_text(job_id: str, part: Literal["title", "body"]):
        return PlainTextResponse(text_part(service.get(job_id), part), headers={
            "Content-Disposition": f'attachment; filename="{part}.txt"',
            "X-Content-Type-Options": "nosniff",
        })

    @app.delete("/api/jobs/{job_id}", status_code=204)
    async def delete_job(job_id: str):
        service.delete(job_id)
        return Response(status_code=204)

    def artifact_response(job_id: str, kind: str) -> FileResponse:
        path = service.artifact(job_id, kind)
        return FileResponse(path, headers={"X-Content-Type-Options": "nosniff"})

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
