from pathlib import Path

from app.domain import JobStatus, MediaMetadata, ParsedInput, Platform
from app.extractor import ExtractorError
from app.job_store import JobStore
from app.storage import Storage
from app.task_runner import TaskRunner


class ImmediateExecutor:
    def submit(self, function, *args):
        function(*args)


class SuccessfulExtractor:
    def probe(self, _parsed):
        return MediaMetadata("标题", "作者", 10, None, [1080, 720])

    def download(self, _url, job_dir, quality="best"):
        path = job_dir / "video.mp4"
        path.write_bytes(b"video")
        return path

    def find_cover(self, _job_dir):
        return None


class FailingExtractor(SuccessfulExtractor):
    def probe(self, _parsed):
        raise ExtractorError("LOGIN_REQUIRED", "该资源需要登录")


def make_runner(tmp_path: Path, extractor):
    store = JobStore(tmp_path / "jobs.db")
    store.initialize()
    storage = Storage(tmp_path / "artifacts")
    runner = TaskRunner(store, storage, extractor, ImmediateExecutor())
    return runner, store


def test_successful_task_reaches_completed(tmp_path: Path):
    runner, store = make_runner(tmp_path, SuccessfulExtractor())
    parsed = ParsedInput("https://b23.tv/abc", Platform.BILIBILI)
    store.create("job-1", parsed.url, parsed.platform)

    runner.submit("job-1", parsed)

    job = store.get("job-1")
    assert job is not None
    assert job.status is JobStatus.COMPLETED
    assert job.video_filename == "video.mp4"
    assert job.qualities == [1080, 720]


def test_failed_task_keeps_user_facing_error(tmp_path: Path):
    runner, store = make_runner(tmp_path, FailingExtractor())
    parsed = ParsedInput("https://b23.tv/abc", Platform.BILIBILI)
    store.create("job-2", parsed.url, parsed.platform)

    runner.submit("job-2", parsed)

    job = store.get("job-2")
    assert job is not None
    assert job.status is JobStatus.FAILED
    assert job.error_code == "LOGIN_REQUIRED"
    assert job.error_message == "该资源需要登录"
