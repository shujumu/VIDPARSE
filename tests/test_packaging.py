from pathlib import Path


def test_spec_includes_frontend_and_brand_assets():
    text = Path("packaging/vidparse.spec").read_text(encoding="utf-8")

    assert "app/templates" in text
    assert "app/static" in text
    assert '"assets"' in text
    assert '"vidparse.ico"' in text
    assert "app.desktop" in text
