import json
from pathlib import Path
import sys

import pytest

pytest.importorskip("mcp")
from mcp import Client, StdioServerParameters

from app.config import Settings
from app.domain import JobStatus, MediaMetadata, Platform
from app.extractor import ExtractorError
from app.mcp_server import create_server
from app.service import VideoService
from app.transcription import TranscriptionResult, TranscriptSegment


FIXTURE = Path(__file__).parent / "fixtures" / "one-second.mp4"


@pytest.fixture
def service(tmp_path):
    return VideoService(Settings(data_dir=tmp_path / "tasks"), run_jobs_inline=True)


async def call(client, tool, **kwargs):
    result = await client.call_tool(tool, kwargs)
    assert not result.is_error, result.content
    return result.structured_content


@pytest.mark.asyncio
async def test_stdio_client_starts_without_browser_and_sees_full_capabilities(tmp_path):
    params = StdioServerParameters(
        command=sys.executable, args=["-m", "app.mcp_server"],
        env={"APP_DATA_DIR": str(tmp_path), "PYTHONUTF8": "1"},
    )
    async with Client(params, read_timeout_seconds=30) as client:
        tools = {item.name: item for item in (await client.list_tools()).tools}
        assert set(tools) == {
            "get_capabilities", "list_platforms", "parse_video", "list_jobs", "get_job", "wait_for_job",
            "list_qualities", "extract_title", "extract_body", "download_video", "extract_audio",
            "transcribe", "read_transcript", "import_video", "export_file", "retry_job", "delete_job",
        }
        assert all(tool.input_schema and tool.output_schema and tool.description for tool in tools.values())
        assert tools["delete_job"].annotations.destructive_hint
        assert tools["get_job"].annotations.read_only_hint
        assert len((await call(client, "list_platforms"))["platforms"]) == 10
        assert (await call(client, "get_capabilities"))["transport"] == "stdio"
        assert (await call(client, "list_jobs"))["jobs"] == []
        assert (await client.call_tool("parse_video", {"input_text": "http://localhost/movie.mp4"})).is_error
        assert (await client.call_tool("get_job", {"job_id": "../else"})).is_error
        assert (await client.read_resource("vidparse://platforms")).contents
    assert not (tmp_path / "jobs.db").exists()


@pytest.mark.asyncio
async def test_post_text_quality_clips_download_export_and_delete(service, tmp_path):
    service.runner.extractor.probe = lambda _: MediaMetadata(
        "主标题", "作者", 2, None, [720, 360], "第一行\n原文 #标签", ["标签"],
        entry_index=1, media_id="first",
        siblings=[MediaMetadata("第二段", "作者", 1, None, [360], entry_index=2, media_id="second")],
    )

    def download(url, job_dir, quality, **selection):
        assert selection["media_id"] == "second" and selection["entry_index"] == 2
        assert quality == "360"
        (job_dir / "video.mp4").write_bytes(FIXTURE.read_bytes())
        return job_dir / "video.mp4"

    service.runner.extractor.download = download
    async with Client(create_server(service, tmp_path, tmp_path / "exports")) as client:
        first = await call(client, "parse_video", input_text="作品 https://x.com/a/status/123")
        job_id = first["id"]
        assert first["status"] == "ready" and len(first["clips"]) == 2
        assert "https://x.com/" not in json.dumps(first)
        assert (await call(client, "extract_title", job_id=job_id))["title"] == "主标题"
        assert (await call(client, "extract_body", job_id=job_id))["body"] == "第一行\n原文 #标签"
        assert (await call(client, "list_qualities", job_id=job_id))["qualities"] == [720, 360]
        assert (await call(client, "wait_for_job", job_id=job_id))["status"] == "ready"
        assert (await client.read_resource("vidparse://jobs/" + job_id + "/text")).contents
        saved = await call(client, "export_file", job_id=job_id, kind="body")
        assert Path(saved["path"]).read_text(encoding="utf-8") == "第一行\n原文 #标签"
        second = first["clips"][1]["id"]
        assert (await client.call_tool("download_video", {"job_id": second, "quality": "720"})).is_error
        video = await call(client, "download_video", job_id=second)
        assert video["status"] == "completed" and "video" in video["artifacts"]
        assert (await client.call_tool("delete_job", {"job_id": job_id, "confirm": False})).is_error
        assert (await call(client, "delete_job", job_id=job_id, confirm=True))["deleted"]
        assert Path(saved["path"]).is_file() and len((await call(client, "list_jobs"))["jobs"]) == 1


@pytest.mark.asyncio
async def test_local_import_audio_subtitles_and_file_scope(service, tmp_path):
    incoming = tmp_path / "input"
    incoming.mkdir()
    (incoming / "示例.mp4").write_bytes(FIXTURE.read_bytes())
    (tmp_path / "outside.mp4").write_bytes(FIXTURE.read_bytes())
    def fake_audio(source, job_dir):
        audio = job_dir / "audio.m4a"
        audio.write_bytes(b"audio")
        return audio

    service.runner.extractor.extract_local_audio = fake_audio
    service.runner.transcriber.is_available = lambda: True
    service.runner.transcriber.transcribe = lambda _: TranscriptionResult(
        "一句话", [TranscriptSegment(0, 1, "一句话")]
    )
    async with Client(create_server(service, incoming, tmp_path / "exports")) as client:
        for path in ["../outside.mp4", str(tmp_path / "outside.mp4"), "//host/share/file.mp4", "key.txt"]:
            assert (await client.call_tool("import_video", {"path": path})).is_error
        job = await call(client, "import_video", path="示例.mp4")
        job_id = job["id"]
        assert (await call(client, "extract_title", job_id=job_id))["title_source"] == "filename"
        assert (await call(client, "extract_body", job_id=job_id))["body"] is None
        assert (await client.call_tool("export_file", {"job_id": job_id, "kind": "body"})).is_error
        assert (await call(client, "extract_audio", job_id=job_id))["artifacts"]["audio"] == ".m4a"
        result = await call(client, "transcribe", job_id=job_id)
        assert "srt" in result["artifacts"]
        page = await call(client, "read_transcript", job_id=job_id, limit=2)
        assert page == {"text": "一句", "next_offset": 2, "format": "txt"}
        tail = await call(client, "read_transcript", job_id=job_id, offset=page["next_offset"])
        assert tail["text"] == "话" and tail["next_offset"] is None
        assert "00:00:01,000" in (await call(client, "read_transcript", job_id=job_id, format="srt"))["text"]
        for kind in ("video", "audio", "title", "transcript", "srt"):
            first = await call(client, "export_file", job_id=job_id, kind=kind)
            another = await call(client, "export_file", job_id=job_id, kind=kind)
            assert Path(first["path"]).parent == tmp_path / "exports"
            assert first["path"] != another["path"]


@pytest.mark.asyncio
async def test_retry_and_no_audio(service, tmp_path):
    def fail(_):
        raise ExtractorError("NO_VIDEO", "未找到视频")

    service.runner.extractor.probe = fail
    async with Client(create_server(service, tmp_path, tmp_path / "out")) as client:
        job = await call(client, "parse_video", input_text="https://v.redd.it/abc")
        assert job["status"] == "failed" and job["error_code"] == "NO_VIDEO"
        service.runner.extractor.probe = lambda _: MediaMetadata("静音", None, 1, None, has_audio=False)
        assert (await call(client, "retry_job", job_id=job["id"]))["status"] == "ready"
        assert (await client.call_tool("extract_audio", {"job_id": job["id"]})).is_error


@pytest.mark.asyncio
async def test_another_client_does_not_interrupt_live_tasks(service, tmp_path):
    def client(instance):
        return Client(create_server(instance, tmp_path, tmp_path / "out"))

    job_id = "a" * 32
    async with client(service):
        service.store.create(job_id, "https://v.redd.it/abc", Platform.REDDIT)
        service.store.update(job_id, status=JobStatus.DOWNLOADING)
        async with client(VideoService(service.settings)) as second:
            job = await call(second, "get_job", job_id=job_id)
            assert job["status"] == "downloading" and job["pending"]
    # An uncompleted job is recoverable once the last client has gone away.
    async with client(VideoService(service.settings)) as restarted:
        job = await call(restarted, "get_job", job_id=job_id)
        assert job["status"] == "ready" and job["error_code"] == "INTERRUPTED"


@pytest.mark.asyncio
async def test_no_placeholder_title_or_spurious_body_is_exported(service, tmp_path):
    service.runner.extractor.probe = lambda _: MediaMetadata(
        "Reddit 视频 abc", None, 2, None, title_source="unavailable",
    )
    async with Client(create_server(service, tmp_path, tmp_path / "out")) as client:
        job = await call(client, "parse_video", input_text="https://v.redd.it/abc")
        assert job["title"] is None and not job["body_available"]
        title = await call(client, "extract_title", job_id=job["id"])
        assert title == {"title": None, "title_source": "unavailable"}
        for part in ("title", "body"):
            assert (await client.call_tool("export_file", {"job_id": job["id"], "kind": part})).is_error
        assert not (tmp_path / "out").exists()
