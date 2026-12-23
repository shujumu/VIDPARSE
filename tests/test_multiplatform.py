from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from yt_dlp.extractor import get_info_extractor

from app.config import Settings
from app.domain import JobStatus, MediaMetadata, Platform
from app.extractor import ExtractorError, YtDlpExtractor
from app.main import create_app
from app.url_parser import SITES, InputError, _ShareRedirect, is_short, parse_input


@pytest.mark.parametrize(
    ("url", "name"),
    [
        ("https://www.douyin.com/video/6961737553342991651", "douyin"),
        ("https://v.douyin.com/Ab_1-/", "douyin"),
        ("https://www.iesdouyin.com/share/video/6961737553342991651/", "douyin"),
        ("https://m.bilibili.com/video/BV13x41117TL?p=2", "bilibili"),
        ("https://b23.tv/Ab345", "bilibili"),
        ("https://x.com/NASA/status/1601995737449263104?s=20", "x"),
        ("https://twitter.com/i/web/status/1234567890", "x"),
        ("https://mobile.twitter.com/u/status/1234567890/video/2", "x"),
        ("https://x.com/i/status/1234567890", "x"),
        ("https://www.youtube.com/watch?v=jNQXAC9IVRw&list=PL123", "youtube"),
        ("https://youtu.be/jNQXAC9IVRw?si=test", "youtube"),
        ("https://m.youtube.com/shorts/jNQXAC9IVRw", "youtube"),
        ("https://www.tiktok.com/@viewer/video/123456789", "tiktok"),
        ("https://vm.tiktok.com/ZMxyz12/", "tiktok"),
        ("https://www.tiktok.com/t/ZMxyz12/", "tiktok"),
        ("https://www.instagram.com/reel/Chunk8-jurw/", "instagram"),
        ("https://instagram.com/p/AbCd123/", "instagram"),
        ("https://www.xiaohongshu.com/explore/6411cf99000000001300b6d9", "xiaohongshu"),
        ("http://xhslink.com/a/aBC123", "xiaohongshu"),
        ("https://weibo.com/7827771738/N4xlMvjhI", "weibo"),
        ("https://m.weibo.cn/detail/4189191225395228", "weibo"),
        ("https://weibo.com/tv/show/1034:4864452803625012", "weibo"),
        ("https://vimeo.com/76979871", "vimeo"),
        ("https://player.vimeo.com/video/76979871", "vimeo"),
        ("https://www.reddit.com/r/aww/comments/90bu6w/cat/", "reddit"),
        ("https://redd.it/90bu6w", "reddit"),
        ("https://www.reddit.com/r/aww/s/XyZ987", "reddit"),
    ],
)
def test_share_links(url, name):
    parsed = parse_input(f"看看这个【{url}】，复制打开")
    assert parsed.platform.value == name
    assert "复制" not in parsed.url
    if not is_short(parsed.url):
        assert any(
            get_info_extractor(ie).suitable(parsed.url)
            for ie in SITES[parsed.platform].extractors
        )


@pytest.mark.parametrize(
    "bad_link",
    [
        "https://x.com.invalid.test/test/status/123",
        "https://other.x.com/user/status/123",
        "https://x.com/anyone",
        "https://x.com/foo/status/123/video/0",
        "https://x.com/redirect?url=https://127.0.0.1/",
        "https://x.com@127.0.0.1/u/status/123",
        "https://user@x.com/u/status/123",
        "https://x.com:8999/u/status/123",
        "https://x.com:broken/u/status/123",
        "http://[::1",
        "http://localhost/private.mp4",
        "https://www.youtube.com/playlist?list=PL123",
        "https://www.youtube.com/@username",
        "https://www.instagram.com/username/",
        "https://www.tiktok.com/@username",
        "https://www.bilibili.com/blackboard/redirect",
        "https://www.reddit.com/r/aww/",
        "https://www.xiaohongshu.com/user/profile/ab",
        "file:///private.avi",
    ],
)
def test_non_video_or_untrusted_link_is_rejected(bad_link):
    with pytest.raises(InputError):
        parse_input(bad_link)


def test_keep_selected_media_and_strip_unrelated_tracking():
    parsed = parse_input("https://example.org 分享 https://mobile.twitter.com/user/status/12345/video/2?s=20。")
    assert parsed.url == "https://x.com/user/status/12345/video/2"
    assert parse_input("https://youtu.be/jNQXAC9IVRw?si=share").url == (
        "https://www.youtube.com/watch?v=jNQXAC9IVRw"
    )
    assert parse_input("https://www.douyin.com/?modal_id=123456789").url.endswith("/video/123456789")


def test_short_link_reports_expired_share_without_following_untrusted_hosts():
    handler = _ShareRedirect(Platform.XIAOHONGSHU)
    with pytest.raises(InputError, match="失效"):
        handler.redirect_request(None, None, 302, "", {}, "https://www.xiaohongshu.com/404")
    with pytest.raises(InputError, match="其他网站"):
        handler.redirect_request(None, None, 302, "", {}, "https://127.0.0.1/video")
    url = "https://www.xiaohongshu.com/discovery/item/674051740000000007027a15?test=1"
    assert parse_input(url).url == url


@pytest.mark.parametrize(
    ("message", "code"),
    [
        ("This format is DRM protected", "PROTECTED"),
        ("Unable to download webpage: HTTP Error 404: Not Found", "RESOURCE_UNAVAILABLE"),
        ("HTTP Error 401: Unauthorized", "LOGIN_REQUIRED"),
        ("Blocked due to its TLS fingerprint. Try cookies", "ACCESS_RESTRICTED"),
        ("Cannot download embed-only video without embedding URL", "ACCESS_RESTRICTED"),
        ("[twitter] 429003: No video could be found", "NO_VIDEO"),
        ("HTTP Error 429: Too Many Requests", "RATE_LIMITED"),
        ("ID drmXX: connection timed out", "NETWORK"),
    ],
)
def test_errors_have_actionable_categories(message, code):
    assert ExtractorError.from_message(message).code == code


class Playlist:
    def __init__(self, options, info):
        self.options = options
        self.info = info

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass

    def extract_info(self, url, download):
        assert self.options["allowed_extractors"] == ["twitter"]
        assert "cookiefile" not in self.options
        if not download:
            return self.info
        item = self.info["entries"][int(self.options["playlist_items"]) - 1]
        self.options["match_filter"](item, incomplete=False)
        name = "audio.m4a" if "postprocessors" in self.options else "video.mp4"
        (Path(self.options["paths"]["home"]) / name).write_text(item["id"])
        return item


X_LINK = "https://x.com/author/status/123456"


def test_x_clips_keep_original_indices_own_media_and_do_not_use_douyin_session(tmp_path):
    info = {"entries": [
        {"id": "first", "title": "片段一", "formats": [
            {"width": 1280, "height": 720, "vcodec": "avc1", "acodec": "aac"},
            {"height": 180, "ext": "jpg"},
        ]},
        None,
        {"id": "third", "title": "片段三", "formats": [
            {"width": 320, "height": 568, "vcodec": "avc1", "acodec": "none"},
        ]},
    ]}
    app = create_app(Settings(data_dir=tmp_path), run_jobs_inline=True)
    extractor = app.state.runner.extractor
    extractor.ffmpeg_path = None
    cookies = tmp_path / "local.txt"
    cookies.write_text("test")
    extractor.set_cookie_file(cookies, Platform.DOUYIN)
    extractor.ydl_factory = lambda options: Playlist(options, info)
    with TestClient(app) as client:
        job = client.post("/api/jobs", json={"input_text": X_LINK}).json()
        assert job["dimensions"] == {"720": 1280}
        assert [clip["index"] for clip in job["clips"]] == [1, 3]
        first, third = ["/api/jobs/" + clip["id"] for clip in job["clips"]]
        assert client.get(third).json()["has_audio"] is False
        assert client.post(third + "/audio").status_code == 422
        assert client.post(third + "/transcribe").status_code == 422
        assert client.post(third + "/download", json={"quality": "720"}).status_code == 422
        info["entries"][2]["id"] = "changed"
        failed = client.post(third + "/download", json={"quality": "568"}).json()
        assert failed["error_code"] == "MEDIA_CHANGED" and failed["video_url"] is None
        info["entries"][2]["id"] = "third"
        result = client.post(third + "/download", json={"quality": "568"}).json()
        assert result["selected_quality"] == "568" and result["error_code"] is None
        assert client.get(result["video_url"]).content == b"third"
        audio = client.post(first + "/audio").json()
        assert client.get(audio["audio_url"]).content == b"first"
        assert client.get(first).json()["video_url"] is None
        assert client.delete(first).status_code == 204
        assert len(client.get(third).json()["clips"]) == 1
        assert client.get(result["video_url"]).content == b"third"


@pytest.mark.parametrize("formats", [[], [{"vcodec": "none", "ext": "m4a"}], [{"ext": "jpg"}]])
def test_posts_without_video_fail_before_download(formats):
    extractor = YtDlpExtractor(ydl_factory=lambda opts: Playlist(opts, {"formats": formats}))
    with pytest.raises(ExtractorError) as exc:
        extractor.probe(parse_input(X_LINK))
    assert exc.value.code == "NO_VIDEO"


def test_restart_recovers_interrupted_jobs_and_retry_reuses_task(tmp_path):
    app = create_app(Settings(data_dir=tmp_path), run_jobs_inline=True)
    store = app.state.store
    store.initialize()
    for job_id, state in [("a", JobStatus.PARSING), ("b", JobStatus.DOWNLOADING)]:
        store.create(job_id, X_LINK, Platform.X)
        store.update(job_id, status=state)
    app.state.runner.extractor.probe = lambda _: MediaMetadata("重试成功", None, 2, None, [720])
    with TestClient(app) as client:
        assert client.get("/api/jobs/a").json()["error_code"] == "INTERRUPTED"
        assert client.get("/api/jobs/b").json()["status"] == "ready"
        job = client.post("/api/jobs/a/retry").json()
        assert job["id"] == "a" and job["status"] == "ready"
        assert not job["error_code"]
        assert client.post("/api/jobs/a/retry").status_code == 409
        assert store.claim_download("a", "720")
        assert client.delete("/api/jobs/a").status_code == 409
        assert len(client.get("/api/jobs").json()) == 2


@pytest.mark.parametrize(("data", "status"), [(b"", 422), (b"not video", 422), (b"0" * 21, 413)])
def test_invalid_upload_does_not_add_to_history_or_leave_files(tmp_path, data, status):
    app = create_app(Settings(data_dir=tmp_path, max_upload_bytes=20), run_jobs_inline=True)
    with TestClient(app) as client:
        response = client.post("/api/uploads", files={"file": ("clip.mp4", data, "video/mp4")})
        assert response.status_code == status
        assert not client.get("/api/jobs").json()
        assert not list(app.state.storage.artifacts_dir.iterdir())


def test_locked_artifact_can_be_deleted_on_retry_without_losing_the_job(tmp_path, monkeypatch):
    app = create_app(Settings(data_dir=tmp_path), run_jobs_inline=True)
    with TestClient(app) as client:
        store = app.state.store
        store.create("clip", X_LINK, Platform.X)
        store.update("clip", status=JobStatus.COMPLETED, transcript="字幕", transcript_segments=[{"start": 0}])
        with monkeypatch.context() as m:
            def locked(_):
                raise PermissionError()
            m.setattr(app.state.storage, "delete_job", locked)
            assert client.delete("/api/jobs/clip").status_code == 409
        row = client.get("/api/jobs?summary=true").json()[0]
        assert "transcript_segments" not in row and "transcript" not in row
        assert client.get("/api/jobs/clip").json()["transcript"] == "字幕"
        assert client.delete("/api/jobs/clip").status_code == 204
