from pathlib import Path

from fastapi.testclient import TestClient

from app.config import Settings
from app.domain import JobStatus, Platform
from app.main import create_app
from app.transcription import TranscriptionResult, TranscriptSegment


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
            "description": "示例简介",
            "tags": ["示例标签"],
        },
    )()

    def fake_download(_url, job_dir, quality="best"):
        selected.append(quality)
        path = job_dir / "video.mp4"
        path.write_bytes(b"video")
        return path

    app.state.runner.extractor.download = fake_download
    def fake_audio(_url, job_dir):
        path = job_dir / "audio.m4a"
        path.write_bytes(b"audio")
        return path

    app.state.runner.extractor.download_audio = fake_audio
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


def test_job_exposes_metadata_and_audio_download(tmp_path: Path):
    app, _selected = make_selectable_app(tmp_path, [720])
    with TestClient(app) as client:
        job = client.post(
            "/api/jobs", json={"input_text": "https://b23.tv/abc"}
        ).json()

        assert job["description"] == "示例简介"
        assert job["tags"] == ["示例标签"]

        response = client.post(f"/api/jobs/{job['id']}/audio")
        payload = response.json()

        assert response.status_code == 202
        assert payload["audio_url"]
        assert client.get(payload["audio_url"]).content == b"audio"


def test_job_transcribes_audio_and_exposes_text_download(tmp_path: Path):
    app, _selected = make_selectable_app(tmp_path, [720])
    app.state.runner.transcriber = type(
        "Transcriber",
        (),
        {
            "transcribe": lambda _self, _path: TranscriptionResult(
                "第一句。\n第二句。",
                [
                    TranscriptSegment(0.0, 1.0, "第一句。"),
                    TranscriptSegment(1.0, 2.0, "第二句。"),
                ],
            )
        },
    )()

    with TestClient(app) as client:
        job = client.post(
            "/api/jobs", json={"input_text": "https://b23.tv/abc"}
        ).json()
        response = client.post(f"/api/jobs/{job['id']}/transcribe")
        payload = response.json()

        assert response.status_code == 202
        assert payload["transcript"] == "第一句。\n第二句。"
        assert client.get(payload["transcript_url"]).text == "第一句。\n第二句。"
        assert payload["transcript_segments"] == [
            {"start": 0.0, "end": 1.0, "text": "第一句。"},
            {"start": 1.0, "end": 2.0, "text": "第二句。"},
        ]
        assert payload["srt_url"] == f"/api/jobs/{job['id']}/srt"
        assert client.get(payload["srt_url"]).text == (
            "1\n00:00:00,000 --> 00:00:01,000\n第一句。\n\n"
            "2\n00:00:01,000 --> 00:00:02,000\n第二句。\n"
        )


def test_lists_recent_jobs_newest_first(tmp_path: Path):
    app = create_app(Settings(data_dir=tmp_path), run_jobs_inline=True)
    with TestClient(app) as client:
        older = app.state.store.create(
            "older", "https://b23.tv/older", Platform.BILIBILI
        )
        newer = app.state.store.create(
            "newer", "https://b23.tv/newer", older.platform
        )
        response = client.get("/api/jobs")

    assert response.status_code == 200
    assert [job["id"] for job in response.json()] == [newer.id, older.id]


def test_delete_job_removes_record_and_artifacts(tmp_path: Path):
    app = create_app(Settings(data_dir=tmp_path), run_jobs_inline=True)
    with TestClient(app) as client:
        job = client.post(
            "/api/uploads",
            files={"file": ("clip.mp4", b"video", "video/mp4")},
        ).json()
        job_dir = app.state.storage.artifacts_dir / job["id"]

        response = client.delete(f"/api/jobs/{job['id']}")

        assert response.status_code == 204
        assert client.get(f"/api/jobs/{job['id']}").status_code == 404
        assert not job_dir.exists()


def test_delete_missing_job_returns_404(tmp_path: Path):
    app = create_app(Settings(data_dir=tmp_path), run_jobs_inline=True)
    with TestClient(app) as client:
        response = client.delete("/api/jobs/not-found")

    assert response.status_code == 404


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


def test_local_upload_can_extract_audio(tmp_path: Path):
    app = create_app(Settings(data_dir=tmp_path), run_jobs_inline=True)

    def fake_local_audio(_video_path, job_dir):
        audio_path = job_dir / "audio.m4a"
        audio_path.write_bytes(b"audio")
        return audio_path

    app.state.runner.extractor.extract_local_audio = fake_local_audio
    with TestClient(app) as client:
        uploaded = client.post(
            "/api/uploads",
            files={"file": ("clip.mp4", b"video", "video/mp4")},
        ).json()
        response = client.post(f"/api/jobs/{uploaded['id']}/audio")
        payload = response.json()

        assert response.status_code == 202
        assert client.get(payload["audio_url"]).content == b"audio"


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
    assert 'id="audio-download"' in response.text
    assert 'id="transcribe-button"' in response.text
    assert 'id="transcript-output"' in response.text
    assert 'id="history-list"' in response.text
    assert 'id="copy-transcript"' in response.text
    assert 'id="srt-download"' in response.text
    assert 'id="delete-job"' in response.text
    assert 'id="audio-error"' in response.text
    assert 'id="transcription-error"' in response.text
    assert "下载所选画质" in response.text
    assert '<link rel="icon" href="data:,">' in response.text


def test_health_reports_runtime_capabilities(tmp_path: Path):
    app = create_app(Settings(data_dir=tmp_path), run_jobs_inline=True)

    with TestClient(app) as client:
        response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert isinstance(response.json()["ffmpeg_available"], bool)
    assert isinstance(response.json()["transcription_available"], bool)
