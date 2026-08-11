import sqlite3
from datetime import datetime, timedelta, timezone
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


def test_claim_action_only_starts_from_available_status(tmp_path: Path):
    store = JobStore(tmp_path / "jobs.db")
    store.initialize()
    store.create("job-1", "https://b23.tv/abc", Platform.BILIBILI)
    store.update("job-1", status=JobStatus.READY)

    assert store.claim_action("job-1", JobStatus.PROCESSING_AUDIO) is True
    assert store.claim_action("job-1", JobStatus.PROCESSING_AUDIO) is False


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
    assert job.audio_error is None
    assert job.transcription_error is None
    assert job.transcript_segments == []
    assert job.srt_filename is None


def test_list_recent_orders_newest_first(tmp_path: Path):
    store = JobStore(tmp_path / "jobs.db")
    store.initialize()
    store.create("older", "https://b23.tv/old", Platform.BILIBILI)
    store.create("newer", "https://b23.tv/new", Platform.BILIBILI)
    with sqlite3.connect(store.db_path) as connection:
        connection.execute(
            "UPDATE jobs SET created_at = ? WHERE id = ?",
            ("2026-01-01T00:00:00+00:00", "older"),
        )
        connection.execute(
            "UPDATE jobs SET created_at = ? WHERE id = ?",
            ("2026-01-02T00:00:00+00:00", "newer"),
        )

    assert [job.id for job in store.list_recent()] == ["newer", "older"]


def test_list_expired_includes_jobs_without_artifact_directories(tmp_path: Path):
    store = JobStore(tmp_path / "jobs.db")
    store.initialize()
    store.create("old", "https://b23.tv/old", Platform.BILIBILI)
    store.create("fresh", "https://b23.tv/new", Platform.BILIBILI)
    old_time = (datetime.now(timezone.utc) - timedelta(hours=169)).isoformat()
    with sqlite3.connect(store.db_path) as connection:
        connection.execute(
            "UPDATE jobs SET created_at = ? WHERE id = ?", (old_time, "old")
        )

    assert store.list_expired(ttl_hours=168) == ["old"]


def test_delete_and_delete_many_remove_records(tmp_path: Path):
    store = JobStore(tmp_path / "jobs.db")
    store.initialize()
    for job_id in ("one", "two", "three"):
        store.create(job_id, f"https://b23.tv/{job_id}", Platform.BILIBILI)

    assert store.delete("one") is True
    assert store.delete("missing") is False
    assert store.delete_many(["two", "three"]) == 2
    assert store.list_recent() == []
