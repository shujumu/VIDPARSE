from pathlib import Path

from fastapi.testclient import TestClient

from app.config import Settings
from app.domain import JobStatus
from app.main import create_app


def make_selectable_app(tmp_path: Path, qualities: list[int]):
    app = create_app(Settings(data_dir=tmp_path), run_jobs_inline=True)
    selected: list[str] = []
    app.state.runner.extractor.probe = lambda _parsed: type(
        "Metadata",
        (),
        {
            "title": "示例",
            "author": "作者",
            "duration": 3,
            "qualities": qualities,
        },
    )()

    def fake_download(_url, job_dir, quality="best"):
        selected.append(quality)
        path = job_dir / "video.mp4"
        path.write_bytes(b"video")
        return path

    app.state.runner.extractor.download = fake_download
    app.state.runner.extractor.find_cover = lambda _job_dir: None
    return app, selected


def test_job_waits_for_quality_then_downloads_selected_format(tmp_path: Path):
    app, selected = make_selectable_app(tmp_path, [1080, 720])

    with TestClient(app) as client:
        created = client.post(
            "/api/jobs", json={"input_text": "https://b23.tv/abc"}
        ).json()
        assert created["status"] == JobStatus.READY.value
        assert created["video_url"] is None
        assert created["selected_quality"] is None

        response = client.post(
            f"/api/jobs/{created['id']}/download",
            json={"quality": "720"},
        )

        assert response.status_code == 202
        payload = response.json()
        assert payload["status"] == JobStatus.COMPLETED.value
        assert payload["selected_quality"] == "720"
        assert selected == ["720"]
        video = client.get(payload["video_url"])
        assert video.status_code == 200
        assert video.content == b"video"


def test_download_rejects_unavailable_quality(tmp_path: Path):
    app, selected = make_selectable_app(tmp_path, [1080, 720])
    with TestClient(app) as client:
        job = client.post(
            "/api/jobs", json={"input_text": "https://b23.tv/abc"}
        ).json()
        response = client.post(
            f"/api/jobs/{job['id']}/download", json={"quality": "480"}
        )

    assert response.status_code == 422
    assert selected == []


def test_download_rejects_second_submission(tmp_path: Path):
    app, selected = make_selectable_app(tmp_path, [720])
    with TestClient(app) as client:
        job = client.post(
            "/api/jobs", json={"input_text": "https://b23.tv/abc"}
        ).json()
        first = client.post(
            f"/api/jobs/{job['id']}/download", json={"quality": "720"}
        )
        second = client.post(
            f"/api/jobs/{job['id']}/download", json={"quality": "720"}
        )

    assert first.status_code == 202
    assert second.status_code == 409
    assert selected == ["720"]


def test_platform_default_quality_uses_best(tmp_path: Path):
    app, selected = make_selectable_app(tmp_path, [])
    with TestClient(app) as client:
        job = client.post(
            "/api/jobs", json={"input_text": "https://b23.tv/abc"}
        ).json()
        response = client.post(
            f"/api/jobs/{job['id']}/download", json={"quality": "best"}
        )

    assert response.status_code == 202
    assert selected == ["best"]


def test_rejects_unsupported_link(tmp_path: Path):
    app = create_app(Settings(data_dir=tmp_path), run_jobs_inline=True)
    with TestClient(app) as client:
        response = client.post(
            "/api/jobs", json={"input_text": "https://example.com/video"}
        )

    assert response.status_code == 422


def test_missing_job_returns_404(tmp_path: Path):
    app = create_app(Settings(data_dir=tmp_path), run_jobs_inline=True)
    with TestClient(app) as client:
        response = client.get("/api/jobs/not-found")

    assert response.status_code == 404


def test_local_video_upload_is_saved_as_completed_job(tmp_path: Path):
    app = create_app(Settings(data_dir=tmp_path), run_jobs_inline=True)
    with TestClient(app) as client:
        response = client.post(
            "/api/uploads",
            files={"file": ("clip.mp4", b"video", "video/mp4")},
        )
        assert response.status_code == 201
        payload = response.json()
        assert payload["status"] == "completed"
        assert payload["platform"] == "upload"
        downloaded = client.get(payload["video_url"])
        assert downloaded.content == b"video"


def test_upload_rejects_unsupported_extension(tmp_path: Path):
    app = create_app(Settings(data_dir=tmp_path), run_jobs_inline=True)
    with TestClient(app) as client:
        response = client.post(
            "/api/uploads",
            files={"file": ("notes.txt", b"text", "text/plain")},
        )

    assert response.status_code == 415


def test_homepage_contains_tool_controls(tmp_path: Path):
    app = create_app(Settings(data_dir=tmp_path), run_jobs_inline=True)
    with TestClient(app) as client:
        response = client.get("/")

    assert response.status_code == 200
    assert 'id="source-input"' in response.text
    assert 'id="parse-button"' in response.text
    assert 'id="result-panel"' in response.text
    assert 'id="quality-options"' in response.text
    assert 'id="quality-download"' in response.text
    assert "下载所选画质" in response.text
    assert '<link rel="icon" href="data:,">' in response.text
