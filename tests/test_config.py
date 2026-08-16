from pathlib import Path

import app.config as config
from app.config import Settings, find_ffmpeg


def test_settings_resolve_paths_under_data_dir(tmp_path: Path):
    settings = Settings(data_dir=tmp_path)

    assert settings.db_path == tmp_path / "jobs.db"
    assert settings.artifacts_dir == tmp_path / "artifacts"
    assert settings.max_workers == 2
    assert settings.job_ttl_hours == 168


def test_settings_managed_douyin_cookie_path(tmp_path: Path):
    settings = Settings(data_dir=tmp_path)

    assert settings.managed_douyin_cookies_file == (
        tmp_path / "auth" / "douyin-cookies.txt"
    )


def test_find_ffmpeg_accepts_configured_executable(tmp_path: Path):
    executable = tmp_path / "ffmpeg.exe"
    executable.write_bytes(b"")

    assert find_ffmpeg(str(executable)) == str(executable)


def test_find_ffmpeg_uses_packaged_binary(monkeypatch, tmp_path: Path):
    binary = tmp_path / "ffmpeg.exe"
    binary.write_bytes(b"")
    monkeypatch.setattr(config, "packaged_ffmpeg", lambda: binary)

    assert find_ffmpeg(None) == str(binary)


def test_settings_model_dir_defaults_under_data_dir(monkeypatch, tmp_path: Path):
    monkeypatch.setenv("APP_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("APP_WHISPER_MODEL_DIR", raising=False)

    settings = Settings.from_env()

    assert settings.whisper_model_dir == tmp_path / "models"


def test_server_defaults_to_loopback(monkeypatch):
    monkeypatch.delenv("APP_HOST", raising=False)
    monkeypatch.delenv("APP_PORT", raising=False)

    settings = Settings.from_env()

    assert settings.host == "127.0.0.1"
    assert settings.port == 8001
