from pathlib import Path

from app.config import Settings, find_ffmpeg


def test_settings_resolve_paths_under_data_dir(tmp_path: Path):
    settings = Settings(data_dir=tmp_path)

    assert settings.db_path == tmp_path / "jobs.db"
    assert settings.artifacts_dir == tmp_path / "artifacts"
    assert settings.max_workers == 2
    assert settings.job_ttl_hours == 168


def test_find_ffmpeg_accepts_configured_executable(tmp_path: Path):
    executable = tmp_path / "ffmpeg.exe"
    executable.write_bytes(b"")

    assert find_ffmpeg(str(executable)) == str(executable)
