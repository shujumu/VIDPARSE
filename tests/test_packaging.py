from pathlib import Path


def test_spec_includes_frontend_and_brand_assets():
    text = Path("packaging/vidparse.spec").read_text(encoding="utf-8")

    assert "app/templates" in text
    assert "app/static" in text
    assert '"assets"' in text
    assert '"vidparse.ico"' in text
    assert "app.desktop" in text


def test_open_source_files_are_complete():
    required = [
        "LICENSE",
        "CONTRIBUTING.md",
        "SECURITY.md",
        "CHANGELOG.md",
        ".env.example",
    ]

    assert all(Path(name).is_file() for name in required)
    readme = Path("README.md").read_text(encoding="utf-8")
    for phrase in ["Windows 10/11", "macOS", "FFmpeg", "未签名", "APP_DATA_DIR", "MIT"]:
        assert phrase in readme
