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

    def submit(self, job_id: str, parsed: ParsedInput) -> None:
        self.executor.submit(self._run, job_id, parsed)

    def _run(self, job_id: str, parsed: ParsedInput) -> None:
        try:
            self.store.update(job_id, status=JobStatus.PARSING)
            metadata = self.extractor.probe(parsed)
            self.store.update(
                job_id,
                title=metadata.title,
                author=metadata.author,
                duration=metadata.duration,
                qualities=metadata.qualities,
                status=JobStatus.DOWNLOADING,
            )
            job_dir = self.storage.create_job_dir(job_id)
            video_path = self.extractor.download(parsed.url, job_dir)
            cover_path = self.extractor.find_cover(job_dir)
            self.store.update(
                job_id,
                status=JobStatus.COMPLETED,
                video_filename=video_path.name,
                cover_filename=cover_path.name if cover_path else None,
            )
        except ExtractorError as exc:
            self.store.update(
                job_id,
                status=JobStatus.FAILED,
                error_code=exc.code,
                error_message=exc.user_message,
            )
        except Exception:
            logger.exception("Unexpected error while processing job %s", job_id)
            self.store.update(
                job_id,
                status=JobStatus.FAILED,
                error_code="INTERNAL_ERROR",
                error_message="服务器处理失败，请稍后重试",
            )
