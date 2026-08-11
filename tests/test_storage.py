from datetime import datetime, timedelta, timezone
import os
from pathlib import Path

import pytest

from app.storage import Storage


def test_job_directory_is_scoped_under_artifacts(tmp_path: Path):
    storage = Storage(tmp_path)

    job_dir = storage.create_job_dir("abc-123")

    assert job_dir == tmp_path / "abc-123"
    assert job_dir.is_dir()


def test_resolve_artifact_rejects_path_traversal(tmp_path: Path):
    storage = Storage(tmp_path)
    storage.create_job_dir("abc-123")

    with pytest.raises(ValueError):
        storage.resolve_artifact("abc-123", "../secret.txt")


def test_cleanup_removes_only_expired_job_directories(tmp_path: Path):
    storage = Storage(tmp_path)
    old_dir = storage.create_job_dir("old")
    fresh_dir = storage.create_job_dir("fresh")
    old_time = (datetime.now(timezone.utc) - timedelta(hours=25)).timestamp()
    os.utime(old_dir, (old_time, old_time))

    removed = storage.cleanup_expired(ttl_hours=24)

    assert removed == ["old"]
    assert not old_dir.exists()
    assert fresh_dir.exists()


def test_delete_job_is_idempotent(tmp_path: Path):
    storage = Storage(tmp_path)
    job_dir = storage.create_job_dir("abc-123")
    (job_dir / "video.mp4").write_bytes(b"video")

    assert storage.delete_job("abc-123") is True
    assert storage.delete_job("abc-123") is False
    assert not job_dir.exists()
