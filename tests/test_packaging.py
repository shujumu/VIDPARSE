from pathlib import Path


def test_spec_includes_frontend_and_brand_assets():
    text = Path("packaging/vidparse.spec").read_text(encoding="utf-8")

    assert "app/templates" in text
    assert "app/static" in text
    assert '"assets"' in text
    assert '"vidparse.ico"' in text
    assert "app.desktop" in text
    assert '"mcp_server.py"' in text
    assert 'name="VIDPARSE-MCP"' in text


def test_open_source_files_are_complete():
    required = [
        "LICENSE",
        "CONTRIBUTING.md",
        "SECURITY.md",
        "CHANGELOG.md",
        ".env.example",
        "docs/mcp.md",
        "docs/credits.md",
    ]

    assert all(Path(name).is_file() for name in required)
    readme = Path("README.md").read_text(encoding="utf-8")
    for phrase in ["Windows 10/11", "macOS", "FFmpeg", "未签名", "APP_DATA_DIR", "MIT"]:
        assert phrase in readme


def test_ci_covers_windows_and_macos():
    text = Path(".github/workflows/test.yml").read_text(encoding="utf-8")

    assert "windows-latest" in text
    assert "macos-26-intel" in text
    assert 'pytest -m "not live"' in text

    build_text = Path(".github/workflows/build-desktop.yml").read_text(
        encoding="utf-8"
    )
    assert "workflow_dispatch" in build_text
    assert "macos-latest" in build_text
    assert "VIDPARSE.app" in build_text


def test_release_checklist_covers_unsigned_macos_and_checksums():
    text = Path("docs/releasing.md").read_text(encoding="utf-8")

    assert "SHA-256" in text
    assert "未签名" in text
    assert "Windows 10/11" in text
    assert "macOS" in text


def test_cookie_files_are_ignored():
    ignore = Path(".gitignore").read_text(encoding="utf-8")

    assert "cookies.txt" in ignore
    assert "*-cookies.txt" in ignore
