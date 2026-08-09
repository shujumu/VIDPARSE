from pathlib import Path

from fastapi.testclient import TestClient

from app.config import Settings
from app.domain import JobStatus
from app.main import create_app


def test_create_job_and_read_completed_result(tmp_path: Path):
    app = create_app(Settings(data_dir=tmp_path), run_jobs_inline=True)
    app.state.runner.extractor.probe = lambda _parsed: type(
        "Metadata",
        (),
        {"title": "示例", "author": "作者", "duration": 3, "qualities": [720]},
    )()

    def fake_download(_url, job_dir, quality="best"):
        path = job_dir / "video.mp4"
        path.write_bytes(b"video")
        return path

    app.state.runner.extractor.download = fake_download
    app.state.runner.extractor.find_cover = lambda _job_dir: None

    with TestClient(app) as client:
        response = client.post(
            "/api/jobs", json={"input_text": "https://b23.tv/abc"}
        )
        assert response.status_code == 202
        job_id = response.json()["id"]

        result = client.get(f"/api/jobs/{job_id}")
        assert result.status_code == 200
        assert result.json()["status"] == JobStatus.COMPLETED.value
        assert result.json()["video_url"] == f"/api/jobs/{job_id}/video"

        video = client.get(f"/api/jobs/{job_id}/video")
        assert video.status_code == 200
        assert video.content == b"video"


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
    assert '<link rel="icon" href="data:,">' in response.text
