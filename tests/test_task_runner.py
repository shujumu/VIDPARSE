from pathlib import Path

from app.domain import JobStatus, MediaMetadata, ParsedInput, Platform
from app.extractor import ExtractorError
from app.job_store import JobStore
from app.storage import Storage
from app.task_runner import TaskRunner
from app.transcription import (
    TranscriptionError,
    TranscriptionResult,
    TranscriptSegment,
)


class ImmediateExecutor:
    def submit(self, function, *args):
        function(*args)


class SuccessfulExtractor:
    def __init__(self):
        self.downloaded_quality = None
        self.local_audio_source = None

    def probe(self, _parsed):
        return MediaMetadata("标题", "作者", 10, None, [1080, 720], "简介", ["标签"])

    def download(self, _url, job_dir, quality="best"):
        self.downloaded_quality = quality
        path = job_dir / "video.mp4"
        path.write_bytes(b"video")
        return path

    def find_cover(self, _job_dir):
        return None

    def download_audio(self, _url, job_dir):
        path = job_dir / "audio.m4a"
        path.write_bytes(b"audio")
        return path

    def extract_local_audio(self, video_path, job_dir):
        self.local_audio_source = video_path
        path = job_dir / "audio.m4a"
        path.write_bytes(b"audio")
        return path


class FailingExtractor(SuccessfulExtractor):
    def probe(self, _parsed):
        raise ExtractorError("LOGIN_REQUIRED", "该资源需要登录")


class FailingActionExtractor(SuccessfulExtractor):
    def download(self, _url, _job_dir, quality="best"):
        raise ExtractorError("DOWNLOAD_FAILED", "视频下载失败")

    def download_audio(self, _url, _job_dir):
        raise ExtractorError("AUDIO_FAILED", "音频提取失败")


def make_runner(tmp_path: Path, extractor):
    store = JobStore(tmp_path / "jobs.db")
    store.initialize()
    storage = Storage(tmp_path / "artifacts")
    runner = TaskRunner(store, storage, extractor, ImmediateExecutor())
    return runner, store


def test_probe_task_stops_at_ready_without_downloading(tmp_path: Path):
    extractor = SuccessfulExtractor()
    runner, store = make_runner(tmp_path, extractor)
    parsed = ParsedInput("https://b23.tv/abc", Platform.BILIBILI)
    store.create("job-1", parsed.url, parsed.platform)

    runner.submit_probe("job-1", parsed)

    job = store.get("job-1")
    assert job is not None
    assert job.status is JobStatus.READY
    assert job.video_filename is None
    assert job.qualities == [1080, 720]
    assert extractor.downloaded_quality is None


def test_download_task_uses_selected_quality(tmp_path: Path):
    extractor = SuccessfulExtractor()
    runner, store = make_runner(tmp_path, extractor)
    parsed = ParsedInput("https://b23.tv/abc", Platform.BILIBILI)
    store.create("job-1", parsed.url, parsed.platform)
    store.update("job-1", status=JobStatus.READY)
    assert store.claim_download("job-1", "720") is True

    runner.submit_download("job-1", parsed.url, "720")

    job = store.get("job-1")
    assert job is not None
    assert job.status is JobStatus.COMPLETED
    assert job.video_filename == "video.mp4"
    assert extractor.downloaded_quality == "720"


def test_audio_and_transcription_tasks_complete_product_loop(tmp_path: Path):
    extractor = SuccessfulExtractor()
    runner, store = make_runner(tmp_path, extractor)
    runner.transcriber = type(
        "Transcriber",
        (),
        {
            "transcribe": lambda _self, _path: TranscriptionResult(
                text="识别文案",
                segments=[TranscriptSegment(0.0, 1.5, "识别文案")],
            )
        },
    )()
    parsed = ParsedInput("https://b23.tv/abc", Platform.BILIBILI)
    store.create("job-1", parsed.url, parsed.platform)
    store.update("job-1", status=JobStatus.READY)

    runner.submit_audio("job-1", parsed.url)
    runner.submit_transcription("job-1", parsed.url)

    job = store.get("job-1")
    assert job is not None
    assert job.audio_filename == "audio.m4a"
    assert job.transcript == "识别文案"
    assert job.transcript_filename == "transcript.txt"
    assert job.srt_filename == "transcript.srt"
    assert job.transcript_segments == [
        {"start": 0.0, "end": 1.5, "text": "识别文案"}
    ]
    assert (tmp_path / "artifacts" / "job-1" / "transcript.srt").read_text(
        encoding="utf-8"
    ) == "1\n00:00:00,000 --> 00:00:01,500\n识别文案\n"


def test_local_upload_uses_uploaded_video_for_audio_and_transcription(tmp_path: Path):
    extractor = SuccessfulExtractor()
    runner, store = make_runner(tmp_path, extractor)
    runner.transcriber = type(
        "Transcriber",
        (),
        {
            "transcribe": lambda _self, _path: TranscriptionResult(
                "本地文案", [TranscriptSegment(0.0, 1.0, "本地文案")]
            )
        },
    )()
    store.create("upload-1", "upload://clip.mp4", Platform.UPLOAD)
    job_dir = runner.storage.create_job_dir("upload-1")
    video_path = job_dir / "video.mp4"
    video_path.write_bytes(b"video")
    store.update(
        "upload-1", status=JobStatus.COMPLETED, video_filename="video.mp4"
    )

    runner.submit_audio("upload-1", "upload://clip.mp4")
    runner.submit_transcription("upload-1", "upload://clip.mp4")

    job = store.get("upload-1")
    assert job is not None
    assert extractor.local_audio_source == video_path
    assert job.audio_filename == "audio.m4a"
    assert job.transcript == "本地文案"


def test_failed_task_keeps_user_facing_error(tmp_path: Path):
    runner, store = make_runner(tmp_path, FailingExtractor())
    parsed = ParsedInput("https://b23.tv/abc", Platform.BILIBILI)
    store.create("job-2", parsed.url, parsed.platform)

    runner.submit_probe("job-2", parsed)

    job = store.get("job-2")
    assert job is not None
    assert job.status is JobStatus.FAILED
    assert job.error_code == "LOGIN_REQUIRED"
    assert job.error_message == "该资源需要登录"


def test_video_download_failure_restores_ready_state(tmp_path: Path):
    runner, store = make_runner(tmp_path, FailingActionExtractor())
    parsed = ParsedInput("https://b23.tv/abc", Platform.BILIBILI)
    store.create("job-1", parsed.url, parsed.platform)
    store.update("job-1", status=JobStatus.READY, title="标题")
    assert store.claim_download("job-1", "720") is True

    runner.submit_download("job-1", parsed.url, "720")

    job = store.get("job-1")
    assert job is not None
    assert job.status is JobStatus.READY
    assert job.title == "标题"
    assert job.error_message == "视频下载失败"


def test_audio_failure_preserves_job_and_retry_clears_error(tmp_path: Path):
    extractor = FailingActionExtractor()
    runner, store = make_runner(tmp_path, extractor)
    parsed = ParsedInput("https://b23.tv/abc", Platform.BILIBILI)
    store.create("job-1", parsed.url, parsed.platform)
    store.update("job-1", status=JobStatus.READY, title="标题")

    runner.submit_audio("job-1", parsed.url)

    failed = store.get("job-1")
    assert failed is not None
    assert failed.status is JobStatus.READY
    assert failed.title == "标题"
    assert failed.audio_error == "音频提取失败"

    runner.extractor = SuccessfulExtractor()
    runner.submit_audio("job-1", parsed.url)

    retried = store.get("job-1")
    assert retried is not None
    assert retried.audio_filename == "audio.m4a"
    assert retried.audio_error is None


def test_transcription_failure_preserves_existing_audio(tmp_path: Path):
    runner, store = make_runner(tmp_path, SuccessfulExtractor())
    runner.transcriber = type(
        "Transcriber",
        (),
        {
            "transcribe": lambda _self, _path: (_ for _ in ()).throw(
                TranscriptionError("模型暂不可用")
            )
        },
    )()
    parsed = ParsedInput("https://b23.tv/abc", Platform.BILIBILI)
    store.create("job-1", parsed.url, parsed.platform)
    job_dir = runner.storage.create_job_dir("job-1")
    (job_dir / "audio.m4a").write_bytes(b"audio")
    store.update(
        "job-1",
        status=JobStatus.READY,
        audio_filename="audio.m4a",
    )

    runner.submit_transcription("job-1", parsed.url)

    job = store.get("job-1")
    assert job is not None
    assert job.status is JobStatus.READY
    assert job.audio_filename == "audio.m4a"
    assert job.transcription_error == "模型暂不可用"
