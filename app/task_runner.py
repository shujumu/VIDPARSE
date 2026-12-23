from concurrent.futures import Executor
from dataclasses import asdict
import logging
import uuid

from app.domain import JobStatus, ParsedInput, Platform
from app.extractor import ExtractorError, YtDlpExtractor
from app.job_store import JobRecord, JobStore
from app.media import cache_cover, local_preview
from app.storage import Storage
from app.transcription import (
    TranscriptionError,
    WhisperTranscriber,
    format_srt,
)


logger = logging.getLogger(__name__)


class TaskRunner:
    def __init__(
        self,
        store: JobStore,
        storage: Storage,
        extractor: YtDlpExtractor,
        executor: Executor,
        transcriber: WhisperTranscriber | None = None,
    ):
        self.store = store
        self.storage = storage
        self.extractor = extractor
        self.executor = executor
        self.transcriber = transcriber

    def submit_probe(self, job_id: str, parsed: ParsedInput) -> None:
        self.executor.submit(self._probe, job_id, parsed)

    def _probe(self, job_id: str, parsed: ParsedInput) -> None:
        try:
            self.store.update(job_id, status=JobStatus.PARSING)
            metadata = self.extractor.probe(parsed)
            variants = []
            for index, clip in enumerate([metadata, *metadata.siblings]):
                clip_id = uuid.uuid4().hex if index else job_id
                directory = self.storage.create_job_dir(clip_id)
                cover = cache_cover(clip.thumbnail_url, parsed.platform, directory)
                variants.append((clip_id, clip, cover.name if cover else None))
            self.store.finish_probe(job_id, variants)
        except ExtractorError as exc:
            self._fail(job_id, exc.code, exc.user_message)
        except Exception:
            logger.exception("Unexpected error while probing job %s", job_id)
            self._fail(job_id, "INTERNAL_ERROR", "服务器处理失败，请稍后重试")

    def submit_download(self, job_id: str, url: str, quality: str) -> None:
        self.executor.submit(self._download, job_id, url, quality)

    @staticmethod
    def _selection(job: JobRecord | None) -> dict:
        if job and (job.entry_index or job.media_id):
            return {"entry_index": job.entry_index, "media_id": job.media_id}
        return {}

    def _download(self, job_id: str, url: str, quality: str) -> None:
        try:
            job_dir = self.storage.create_job_dir(job_id)
            current = self.store.get(job_id)
            video_path = self.extractor.download(url, job_dir, quality, **self._selection(current))
            cover_path = self.extractor.find_cover(job_dir)
            measured = {}
            inspect = current and current.platform in {
                Platform.DOUYIN, Platform.XIAOHONGSHU, Platform.REDDIT, Platform.VIMEO,
            }
            if (inspect or not cover_path) and isinstance(self.extractor, YtDlpExtractor):
                try:
                    media = local_preview(
                        self.extractor.ffmpeg_path, video_path,
                        validate=bool(inspect),
                        make_cover=not cover_path,
                    )
                except ValueError as exc:
                    raise ExtractorError("INVALID_MEDIA", "平台没有返回有效视频，请重新解析链接") from exc
                cover_path = cover_path or media.cover
                if media.duration:
                    measured["duration"] = media.duration
                if media.has_audio is not None:
                    measured["has_audio"] = media.has_audio
                if inspect and media.width and media.height:
                    actual = str(media.height)
                    measured["selected_quality"] = actual
                    measured["dimensions"] = {**current.dimensions, actual: media.width}
            self.store.update(
                job_id,
                status=JobStatus.COMPLETED,
                video_filename=video_path.name,
                cover_filename=cover_path.name if cover_path else None,
                error_code=None,
                error_message=None,
                **measured,
            )
        except ExtractorError as exc:
            self.store.update(
                job_id,
                status=JobStatus.READY,
                error_code=exc.code,
                error_message=exc.user_message,
            )
        except Exception:
            logger.exception("Unexpected error while downloading job %s", job_id)
            self.store.update(
                job_id,
                status=JobStatus.READY,
                error_code="INTERNAL_ERROR",
                error_message="视频下载失败，请稍后重试",
            )

    def submit_audio(self, job_id: str, url: str) -> None:
        self.executor.submit(self._audio, job_id, url)

    def _audio(self, job_id: str, url: str) -> None:
        try:
            job_dir = self.storage.create_job_dir(job_id)
            audio_path = self._obtain_audio(job_id, url, job_dir)
            current = self.store.get(job_id)
            final_status = (
                JobStatus.COMPLETED
                if current and current.video_filename
                else JobStatus.READY
            )
            self.store.update(
                job_id,
                status=final_status,
                audio_filename=audio_path.name,
                audio_error=None,
            )
        except ExtractorError as exc:
            self._restore_action(job_id, "audio_error", exc.user_message)
        except Exception:
            logger.exception("Unexpected error while downloading audio for job %s", job_id)
            self._restore_action(
                job_id, "audio_error", "音频提取失败，请稍后重试"
            )

    def submit_transcription(self, job_id: str, url: str) -> None:
        self.executor.submit(self._transcribe, job_id, url)

    def _transcribe(self, job_id: str, url: str) -> None:
        try:
            if self.transcriber is None:
                raise TranscriptionError("语音识别服务尚未配置")
            job_dir = self.storage.create_job_dir(job_id)
            current = self.store.get(job_id)
            if current and current.audio_filename:
                audio_path = self.storage.resolve_artifact(
                    job_id, current.audio_filename
                )
            else:
                audio_path = self._obtain_audio(job_id, url, job_dir)
            result = self.transcriber.transcribe(audio_path)
            transcript_path = job_dir / "transcript.txt"
            transcript_path.write_text(
                result.text, encoding="utf-8", newline="\n"
            )
            srt_path = job_dir / "transcript.srt"
            srt_path.write_text(
                format_srt(result), encoding="utf-8", newline="\n"
            )
            current = self.store.get(job_id)
            final_status = (
                JobStatus.COMPLETED
                if current and current.video_filename
                else JobStatus.READY
            )
            self.store.update(
                job_id,
                status=final_status,
                audio_filename=audio_path.name,
                transcript=result.text,
                transcript_filename=transcript_path.name,
                transcript_segments=[
                    asdict(segment) for segment in result.segments
                ],
                srt_filename=srt_path.name,
                transcription_error=None,
            )
        except TranscriptionError as exc:
            self._restore_action(job_id, "transcription_error", str(exc))
        except ExtractorError as exc:
            self._restore_action(
                job_id, "transcription_error", exc.user_message
            )
        except Exception:
            logger.exception("Unexpected error while transcribing job %s", job_id)
            self._restore_action(
                job_id,
                "transcription_error",
                "文案提取失败，请稍后重试",
            )

    def _obtain_audio(self, job_id: str, url: str, job_dir):
        current = self.store.get(job_id)
        if current and (current.video_filename or current.platform.value == "upload"):
            if not current.video_filename:
                raise ExtractorError("OUTPUT_MISSING", "未找到本地视频文件")
            video_path = self.storage.resolve_artifact(
                job_id, current.video_filename
            )
            return self.extractor.extract_local_audio(video_path, job_dir)
        return self.extractor.download_audio(url, job_dir, **self._selection(current))

    def _restore_action(self, job_id: str, field: str, message: str) -> None:
        current = self.store.get(job_id)
        status = (
            JobStatus.COMPLETED
            if current and current.video_filename
            else JobStatus.READY
        )
        self.store.update(job_id, status=status, **{field: message})

    def _fail(self, job_id: str, code: str, message: str) -> None:
        self.store.update(
            job_id,
            status=JobStatus.FAILED,
            error_code=code,
            error_message=message,
        )
