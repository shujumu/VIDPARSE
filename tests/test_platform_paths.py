from pathlib import Path

from app.platform_paths import default_data_dir


def test_windows_data_dir_uses_local_app_data(monkeypatch, tmp_path: Path):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))

    assert default_data_dir("win32") == tmp_path / "VIDPARSE"


def test_macos_data_dir_uses_application_support(monkeypatch, tmp_path: Path):
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))

    assert default_data_dir("darwin") == (
        tmp_path / "Library" / "Application Support" / "VIDPARSE"
    )
