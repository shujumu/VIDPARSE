from pathlib import Path

from app.config import Settings


def test_settings_resolve_paths_under_data_dir(tmp_path: Path):
    settings = Settings(data_dir=tmp_path)

    assert settings.db_path == tmp_path / "jobs.db"
    assert settings.artifacts_dir == tmp_path / "artifacts"
    assert settings.max_workers == 2
    assert settings.job_ttl_hours == 24
