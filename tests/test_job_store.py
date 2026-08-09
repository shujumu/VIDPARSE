from pathlib import Path

from app.domain import JobStatus, Platform
from app.job_store import JobStore


def test_create_update_and_reload_job(tmp_path: Path):
    store = JobStore(tmp_path / "jobs.db")
    store.initialize()

    store.create("job-1", "https://b23.tv/abc", Platform.BILIBILI)
    store.update(
        "job-1",
        status=JobStatus.COMPLETED,
        title="测试视频",
        video_filename="video.mp4",
        qualities=[1080, 720],
    )
    job = store.get("job-1")

    assert job is not None
    assert job.status is JobStatus.COMPLETED
    assert job.platform is Platform.BILIBILI
    assert job.title == "测试视频"
    assert job.qualities == [1080, 720]
    assert job.video_filename == "video.mp4"
