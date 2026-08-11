import sqlite3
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


def test_claim_download_only_succeeds_once(tmp_path: Path):
    store = JobStore(tmp_path / "jobs.db")
    store.initialize()
    store.create("job-1", "https://b23.tv/abc", Platform.BILIBILI)
    store.update("job-1", status=JobStatus.READY)

    assert store.claim_download("job-1", "720") is True
    assert store.claim_download("job-1", "1080") is False

    job = store.get("job-1")
    assert job is not None
    assert job.status is JobStatus.DOWNLOADING
    assert job.selected_quality == "720"


def test_job_stores_audio_filename(tmp_path: Path):
    store = JobStore(tmp_path / "jobs.db")
    store.initialize()
    store.create("job-1", "https://b23.tv/abc", Platform.BILIBILI)

    store.update("job-1", audio_filename="audio.m4a")

    job = store.get("job-1")
    assert job is not None
    assert job.audio_filename == "audio.m4a"


def test_initialize_migrates_database_without_selected_quality(tmp_path: Path):
    db_path = tmp_path / "jobs.db"
    with sqlite3.connect(db_path) as connection:
        connection.execute(
            """
            CREATE TABLE jobs (
                id TEXT PRIMARY KEY,
                source_url TEXT NOT NULL,
                platform TEXT NOT NULL,
                status TEXT NOT NULL,
                title TEXT,
                author TEXT,
                duration REAL,
                qualities TEXT NOT NULL DEFAULT '[]',
                video_filename TEXT,
                cover_filename TEXT,
                error_code TEXT,
                error_message TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )

    store = JobStore(db_path)
    store.initialize()
    job = store.create("job-1", "https://b23.tv/abc", Platform.BILIBILI)

    assert job.selected_quality is None
