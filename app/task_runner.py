from concurrent.futures import Executor
import logging

from app.domain import JobStatus, ParsedInput
from app.extractor import ExtractorError, YtDlpExtractor
from app.job_store import JobStore
from app.storage import Storage


logger = logging.getLogger(__name__)


class TaskRunner:
    def __init__(
        self,
        store: JobStore,
        storage: Storage,
        extractor: YtDlpExtractor,
        executor: Executor,
    ):
        self.store = store
        self.storage = storage
        self.extractor = extractor
        self.executor = executor

    def submit_probe(self, job_id: str, parsed: ParsedInput) -> None:
        self.executor.submit(self._probe, job_id, parsed)

    def _probe(self, job_id: str, parsed: ParsedInput) -> None:
        try:
            self.store.update(job_id, status=JobStatus.PARSING)
            metadata = self.extractor.probe(parsed)
            self.store.update(
                job_id,
                title=metadata.title,
                author=metadata.author,
                duration=metadata.duration,
                qualities=metadata.qualities,
                status=JobStatus.READY,
            )
        except ExtractorError as exc:
            self._fail(job_id, exc.code, exc.user_message)
        except Exception:
            logger.exception("Unexpected error while probing job %s", job_id)
            self._fail(job_id, "INTERNAL_ERROR", "服务器处理失败，请稍后重试")

    def submit_download(self, job_id: str, url: str, quality: str) -> None:
        self.executor.submit(self._download, job_id, url, quality)

    def _download(self, job_id: str, url: str, quality: str) -> None:
        try:
            job_dir = self.storage.create_job_dir(job_id)
            video_path = self.extractor.download(url, job_dir, quality)
            cover_path = self.extractor.find_cover(job_dir)
            self.store.update(
                job_id,
                status=JobStatus.COMPLETED,
                video_filename=video_path.name,
                cover_filename=cover_path.name if cover_path else None,
            )
        except ExtractorError as exc:
            self._fail(job_id, exc.code, exc.user_message)
        except Exception:
            logger.exception("Unexpected error while downloading job %s", job_id)
            self._fail(job_id, "INTERNAL_ERROR", "服务器处理失败，请稍后重试")

    def _fail(self, job_id: str, code: str, message: str) -> None:
        self.store.update(
            job_id,
            status=JobStatus.FAILED,
            error_code=code,
            error_message=message,
        )
