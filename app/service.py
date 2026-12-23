"""Task lifecycle shared by the web, desktop and stdio front ends."""

import asyncio
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import asynccontextmanager
from pathlib import Path
from typing import BinaryIO
import uuid

from app.config import Settings, find_ffmpeg
from app.domain import JobStatus, Platform
from app.extractor import YtDlpExtractor
from app.job_store import JobRecord, JobStore
from app.media import local_preview
from app.storage import Storage
from app.task_runner import TaskRunner
from app.transcription import WhisperTranscriber
from app.url_parser import InputError, parse_input


class JobError(ValueError):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


def post_text(job: JobRecord) -> dict:
    """Keep original text distinct from the display label and spoken transcript."""
    source = job.title_source or ("filename" if job.platform == Platform.UPLOAD else "legacy")
    title = job.title if source != "unavailable" else None
    return {
        "title": title,
        "title_source": source if title else "unavailable",
        "body": job.description if (job.description or "").strip() else None,
        "tags": job.tags,
    }


def text_part(job: JobRecord, part: str) -> str:
    if part not in {"title", "body"}:
        raise JobError(422, "请选择标题或正文")
    value = post_text(job)[part]
    if not value:
        raise JobError(404, "该作品没有可提取的标题" if part == "title" else "该作品没有可提取的正文")
    return value


class InlineExecutor:
    def submit(self, function, *args):
        future = Future()
        try:
            future.set_result(function(*args))
        except Exception as exc:
            future.set_exception(exc)
        return future


class VideoService:
    def __init__(self, settings: Settings, *, run_jobs_inline: bool = False):
        self.settings = settings
        self.store = JobStore(settings.db_path)
        self.storage = Storage(settings.artifacts_dir)
        self.ffmpeg_path = find_ffmpeg(settings.ffmpeg_path)
        self.transcriber = WhisperTranscriber(settings.whisper_model_dir, settings.whisper_model_name)
        self.executor = InlineExecutor() if run_jobs_inline else ThreadPoolExecutor(max_workers=settings.max_workers)
        self.runner = TaskRunner(
            self.store, self.storage, YtDlpExtractor(self.ffmpeg_path), self.executor, self.transcriber
        )

    @asynccontextmanager
    async def lifespan(self, _app):
        with self.store.session():
            self._clean_expired()
            try:
                yield
            finally:
                if isinstance(self.executor, ThreadPoolExecutor):
                    await asyncio.to_thread(self.executor.shutdown, wait=True)

    def _clean_expired(self) -> None:
        for job_id in self.store.list_expired(self.settings.job_ttl_hours):
            try:
                self.store.delete(job_id, idle_only=True, cleanup=self.storage.delete_job)
            except (OSError, ValueError):
                # A player may still have the file open. Retry on the next launch.
                continue

    def get(self, job_id: str) -> JobRecord:
        job = self.store.get(job_id)
        if job is None:
            raise JobError(404, "任务不存在")
        return job

    def clips(self, job: JobRecord) -> list[JobRecord]:
        return self.store.clips(job.group_id) if job.group_id else []

    def create(self, text: str) -> JobRecord:
        try:
            parsed = parse_input(text)
        except InputError as exc:
            raise JobError(422, str(exc)) from exc
        job_id = uuid.uuid4().hex
        self.store.create(job_id, parsed.url, parsed.platform)
        self.runner.submit_probe(job_id, parsed)
        return self.get(job_id)

    def retry(self, job_id: str) -> JobRecord:
        job = self.get(job_id)
        try:
            parsed = parse_input(job.source_url)
        except InputError as exc:
            raise JobError(422, str(exc)) from exc
        if parsed.platform != job.platform or not self.store.claim_retry(job_id):
            raise JobError(409, "任务当前不能重试")
        self.runner.submit_probe(job_id, parsed)
        return self.get(job_id)

    def download(self, job_id: str, quality: str) -> JobRecord:
        job = self.get(job_id)
        if job.status is not JobStatus.READY:
            raise JobError(409, "任务当前不能开始下载")
        if quality not in ({str(value) for value in job.qualities} or {"best"}):
            raise JobError(422, "所选清晰度不可用")
        if not self.store.claim_download(job_id, quality):
            raise JobError(409, "下载任务已经开始")
        self.runner.submit_download(job_id, job.source_url, quality)
        return self.get(job_id)

    def process_audio(self, job_id: str, *, transcribe: bool = False) -> JobRecord:
        job = self.get(job_id)
        if job.status not in {JobStatus.READY, JobStatus.COMPLETED}:
            raise JobError(409, "任务当前不能处理")
        if job.has_audio is False:
            raise JobError(422, "这段视频没有音轨，无法提取音频或字幕")
        action = JobStatus.TRANSCRIBING if transcribe else JobStatus.PROCESSING_AUDIO
        if not self.store.claim_action(job_id, action):
            raise JobError(409, "文案任务已经开始" if transcribe else "音频任务已经开始")
        if transcribe:
            self.store.update(job_id, transcription_error=None)
            self.runner.submit_transcription(job_id, job.source_url)
        else:
            self.store.update(job_id, audio_error=None)
            self.runner.submit_audio(job_id, job.source_url)
        return self.get(job_id)

    def import_video(self, name: str, stream: BinaryIO) -> JobRecord:
        suffix = Path(name).suffix.lower()
        if suffix not in {".mp4", ".webm", ".mov", ".mkv"}:
            raise JobError(415, "仅支持常见视频文件")
        job_id = uuid.uuid4().hex
        destination = self.storage.create_job_dir(job_id) / f"video{suffix}"
        size = 0
        try:
            with destination.open("xb") as output:
                while chunk := stream.read(1024 * 1024):
                    size += len(chunk)
                    if size > self.settings.max_upload_bytes:
                        raise JobError(413, "上传文件超过大小限制")
                    output.write(chunk)
            if not size:
                raise JobError(422, "文件为空，请选择有效的视频文件")
            try:
                media = local_preview(self.ffmpeg_path, destination, validate=True)
            except ValueError as exc:
                raise JobError(422, str(exc)) from exc
            self.store.create(job_id, f"upload://{Path(name).name}", Platform.UPLOAD)
            self.store.update(
                job_id,
                status=JobStatus.COMPLETED,
                title=Path(name).stem,
                title_source="filename",
                video_filename=destination.name,
                cover_filename=media.cover.name if media.cover else None,
                duration=media.duration,
                has_audio=media.has_audio,
            )
        except Exception:
            self.storage.delete_job(job_id)
            self.store.delete(job_id)
            raise
        return self.get(job_id)

    def delete(self, job_id: str) -> None:
        self.get(job_id)
        try:
            removed = self.store.delete(job_id, idle_only=True, cleanup=self.storage.delete_job)
        except (OSError, ValueError) as exc:
            raise JobError(409, "文件暂时无法删除，请关闭占用文件的程序后重试") from exc
        if not removed:
            raise JobError(409, "任务处理中，请完成后再删除")

    def artifact(self, job_id: str, kind: str) -> Path:
        job = self.get(job_id)
        filename = {
            "video": job.video_filename,
            "audio": job.audio_filename,
            "cover": job.cover_filename,
            "transcript": job.transcript_filename,
            "srt": job.srt_filename,
        }.get(kind)
        if not filename:
            raise JobError(404, "文件不存在")
        try:
            path = self.storage.resolve_artifact(job_id, filename)
        except ValueError as exc:
            raise JobError(400, "非法文件路径") from exc
        if not path.is_file():
            raise JobError(404, "文件已过期")
        return path
