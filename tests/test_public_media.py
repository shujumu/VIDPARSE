"""Offline fixtures for public share pages, with deliberately inert example URLs."""
import json
from io import BytesIO
from pathlib import Path
from xml.etree import ElementTree

import pytest
from fastapi.testclient import TestClient

from app.config import Settings, find_ffmpeg
from app.domain import Platform
from app.extractor import ExtractorError, YtDlpExtractor, _SiteDL
from app.main import create_app
from app.public_media import douyin_video, reddit_video, vimeo_direct, xhs_video
from app.url_parser import InputError, parse_input, read_public_share


@pytest.mark.parametrize(("text", "url"), [
    ("发现好视频 https://v.douyin.com/Sample_2/复制打开抖音", "https://v.douyin.com/Sample_2/"),
    ("小红书 http://xhslink.com/o/Abc123复制后打开小红书", "https://xhslink.com/o/Abc123"),
    ("  xhslink.com/o/Abc123 ", "https://xhslink.com/o/Abc123"),
    ("视频笔记 https://xhslink.cn/o/AbcdE123。", "https://xhslink.cn/o/AbcdE123"),
    ("v.redd.it/abcd1", "https://v.redd.it/abcd1/"),
    ("vimeo.com/488129602", "https://player.vimeo.com/video/488129602"),
])
def test_copy_from_share_card_or_address_bar(text, url):
    assert parse_input(text).url == url


@pytest.mark.parametrize(("section", "mobile"), [("explore", False), ("discovery/item", True)])
def test_xhs_desktop_and_mobile_links_keep_their_layout(monkeypatch, section, mobile):
    url = f"https://www.xiaohongshu.com/{section}/aabbcc?ref=a%2Bb"

    class Opener:
        def open(self, request, timeout):
            assert request.full_url == url
            assert ("Mobile/" in request.get_header("User-agent")) == mobile
            stream = BytesIO(b"story")
            stream.geturl = lambda: url
            return stream

    monkeypatch.setattr("app.url_parser.build_opener", lambda *args: Opener())
    assert read_public_share(url, Platform.XIAOHONGSHU) == (url, "story")


def test_share_does_not_switch_to_a_different_note(monkeypatch):
    class Opener:
        def open(self, request, timeout):
            stream = BytesIO(b"other note")
            stream.geturl = lambda: "https://www.xiaohongshu.com/explore/aa11"
            return stream

    monkeypatch.setattr("app.url_parser.build_opener", lambda *args: Opener())
    with pytest.raises(InputError, match="地址已改变"):
        read_public_share("https://www.xiaohongshu.com/explore/ffee", Platform.XIAOHONGSHU)


def test_douyin_share_keeps_published_url_and_never_claims_original_resolution():
    url = "https://aweme.snssdk.com/aweme/v1/playwm/?video_id=sample"
    movie = {
        "aweme_id": "12345", "desc": "分享作品", "author": {"nickname": "作者"},
        "video": {
            "duration": 5000, "width": 1920, "height": 1080,
            "play_addr": {"url_list": ["http://127.0.0.1/file", url]},
            "cover": {"url_list": ["https://p3.douyinpic.com/a.jpg"]},
        },
    }
    state = {"loaderData": {"video_(id)/page": {"videoInfoRes": {"item_list": [movie]}}}}
    page = "<script>window._ROUTER_DATA = " + json.dumps(state) + ";</script>"
    video = douyin_video(page, "12345")
    assert video["title"] == "分享作品"
    assert video["uploader"] == "作者"
    assert video["duration"] == 5
    assert video["formats"][0]["url"] == url
    assert not video["formats"][0].get("height")
    assert douyin_video(page, "55555") is None


def note_stream():
    return {
        "noteId": "aabbcc", "type": "video", "desc": "标题\n说明", "user": {"nickName": "小红"},
        "imageList": [{"url": "https://sns-webpic-qc.xhscdn.com/pic.jpg"}],
        "video": {"media": {"video": {"drmType": 0}, "stream": {
            "h264": [{"masterUrl": "http://sns-video-qc.xhscdn.com/s/video.mp4?ref=a%2Bb",
                      "duration": 12500, "height": 1280, "width": 720, "audioCodec": "aac"}],
            "h265": [{"masterUrl": "https://cdn.xhscdn.com.fake.test/example.mp4", "height": 2048}],
        }}},
    }


def note_page(data, mobile=True):
    root = ({"noteData": {"data": {"noteData": data}}} if mobile else
            {"note": {"noteDetailMap": {"aabbcc": {"note": data}}}})
    return "<script>window.__INITIAL_STATE__=" + json.dumps(root) + ";</script>"


@pytest.mark.parametrize("mobile", [True, False])
def test_mobile_and_desktop_notes_use_the_requested_video(mobile):
    page = note_page(note_stream(), mobile)
    video = xhs_video(page, "aabbcc")
    assert video["uploader"] == "小红"
    assert video["title"] == "标题"
    assert video["duration"] == 12.5
    assert len(video["formats"]) == 1
    assert video["formats"][0]["url"] == "https://sns-video-qc.xhscdn.com/s/video.mp4?ref=a%2Bb"
    assert video["thumbnail"].endswith(".jpg")
    assert xhs_video(page, "ffff") is None


def test_xhs_rejects_protected_stream_and_non_video_notes():
    note = note_stream()
    note["video"]["media"]["video"]["drmType"] = 1
    with pytest.raises(InputError, match="保护"):
        xhs_video(note_page(note), "aabbcc")
    with pytest.raises(InputError, match="图文"):
        xhs_video(note_page({"noteId": "aabbcc", "type": "normal"}), "aabbcc")
    assert xhs_video("<html>首页</html>", "aabbcc") is None


@pytest.mark.parametrize("link", [
    "https://v.redd.it/c8oic7ppc2751",
    "https://v.redd.it/c8oic7ppc2751/DASH_720.mp4?source=test",
    "https://www.reddit.com/video/c8oic7ppc2751/",
    "https://www.reddit.com/link/abc123/video/c8oic7ppc2751/player?autoplay=false",
    "https://www.reddit.com/media?url=https%3A%2F%2Fv.redd.it%2Fc8oic7ppc2751",
])
def test_reddit_native_links_use_the_same_manifest(link):
    assert parse_input(link).url == "https://v.redd.it/c8oic7ppc2751/"


@pytest.mark.parametrize("link", [
    "https://www.reddit.com/media?url=https%3A%2F%2Fexample.org%2Fdemo",
    "https://v.redd.it/file/../../etc",
    "https://v.redd.it.fake.invalid/abc123",
    "https://www.xhslink.com/m/profile",
    "https://xhslink.cn/m/profile",
    "https://xhslink.cn.fake.example/o/Test",
    "https://player.vimeo.com/external/111.hd.mp4.evil",
    "https://player.vimeo.com/progressive_redirect/playback/111/rendition/hd/file.html",
])
def test_no_generic_external_download(link):
    with pytest.raises(InputError):
        parse_input(link)


@pytest.mark.parametrize("url", [
    "https://player.vimeo.com/progressive_redirect/playback/123456789/rendition/720p/file.mp4?ref=a%2Bb&loc=external",
    "https://player.vimeo.com/external/123456789.hd.mp4?ref=example",
])
def test_vimeo_published_file_link_preserves_query(url):
    parsed = parse_input("视频 " + url + "。")
    assert parsed.platform is Platform.VIMEO
    info = vimeo_direct(parsed.url)
    assert info["id"] == "123456789"
    assert info["formats"][0]["url"] == url


@pytest.mark.parametrize("content", [b"<html>access denied</html>", b"", b"0000ftypisom"])
def test_vimeo_probes_file_header_without_fetching_the_movie(monkeypatch, content):
    def response(self, request):
        assert request.headers.get("Range") == "bytes=0-15"
        return BytesIO(content)

    monkeypatch.setattr(_SiteDL, "urlopen", response)
    parsed = parse_input("https://player.vimeo.com/progressive_redirect/playback/12345/rendition/720p/file.mp4")
    if b"ftyp" in content:
        assert YtDlpExtractor().probe(parsed).qualities == [720]
    else:
        with pytest.raises(ExtractorError, match="MP4"):
            YtDlpExtractor().probe(parsed)


def test_public_share_uses_dedicated_extractor_for_probe(monkeypatch):
    page = note_page(note_stream())
    monkeypatch.setattr("app.extractor.read_public_share", lambda url, site: (
        "https://www.xiaohongshu.com/discovery/item/aabbcc", page
    ))
    meta = YtDlpExtractor().probe(parse_input("http://xhslink.com/o/TestCode"))
    assert meta.author == "小红" and meta.qualities == [1280]
    assert meta.dimensions == {"1280": 720}
    assert meta.has_audio is True
    assert meta.media_id == "aabbcc"


def test_xhs_uses_stream_milliseconds_before_rounded_video_seconds():
    note = note_stream()
    media = note["video"]["media"]
    media["video"]["duration"] = 13
    assert xhs_video(note_page(note), "aabbcc")["duration"] == 12.5
    del media["stream"]["h264"][0]["duration"]
    assert xhs_video(note_page(note), "aabbcc")["duration"] == 13


def test_xhs_one_share_read_and_compatible_codec(monkeypatch, tmp_path):
    note = note_stream()
    note["video"]["media"]["stream"]["h265"] = [{
        "masterUrl": "https://cdn.xhscdn.com/test.mp4", "height": 1280,
        "width": 720, "videoCodec": "hevc", "audioCodec": "aac",
    }]
    reads = []
    parsed = parse_input("分享给你 http://xhslink.com/o/TestCode 打开小红书")
    def read(url, site):
        reads.append(url)
        return "https://www.xiaohongshu.com/discovery/item/aabbcc", note_page(note)

    def save(self, info):
        assert info["vcodec"] == "h264"
        (tmp_path / "video.mp4").write_bytes(b"video")

    monkeypatch.setattr("app.extractor.read_public_share", read)
    monkeypatch.setattr(_SiteDL, "process_info", save)
    extractor = YtDlpExtractor()
    meta = extractor.probe(parsed)
    extractor.download(parsed.url, tmp_path, "1280", media_id=meta.media_id)
    assert reads == [parsed.url]
    monkeypatch.setattr("app.extractor.monotonic", lambda: 1e20)
    extractor.download(parsed.url, tmp_path, "1280", media_id=meta.media_id)
    assert reads == [parsed.url, parsed.url]


def test_public_share_cannot_change_video_at_download(monkeypatch, tmp_path):
    monkeypatch.setattr("app.extractor.read_public_share", lambda url, site: (
        "https://www.xiaohongshu.com/discovery/item/aabbcc", note_page(note_stream())
    ))
    monkeypatch.setattr(_SiteDL, "dl", lambda *args: pytest.fail("wrong video"))
    with pytest.raises(ExtractorError) as err:
        YtDlpExtractor().download("https://xhslink.com/o/TestCode", tmp_path, media_id="ffee")
    assert err.value.code == "MEDIA_CHANGED"


def test_reddit_video_resolves_relative_audio_and_video(monkeypatch):
    doc = ElementTree.fromstring("""
    <MPD xmlns="urn:mpeg:dash:schema:mpd:2011" mediaPresentationDuration="PT4.5S">
      <Period>
        <AdaptationSet mimeType="video/mp4"><Representation id="720" width="1280"
         height="720" codecs="avc1" bandwidth="500000"><BaseURL>DASH_720.mp4</BaseURL>
        </Representation></AdaptationSet>
        <AdaptationSet mimeType="audio/mp4"><Representation id="audio" codecs="mp4a.40.2"
         bandwidth="128000"><BaseURL>DASH_AUDIO_128.mp4</BaseURL></Representation></AdaptationSet>
      </Period>
    </MPD>""")
    monkeypatch.setattr("app.public_media.InfoExtractor._download_xml", lambda *args: doc)
    base = "https://v.redd.it/sample/"
    with _SiteDL({"quiet": True}) as ydl:
        info = reddit_video(base, ydl)
        assert info["duration"] == 4.5
        assert {f["url"] for f in info["formats"]} == {base+"DASH_720.mp4", base+"DASH_AUDIO_128.mp4"}
        ElementTree.SubElement(doc, "ContentProtection")
        with pytest.raises(InputError, match="保护"):
            reddit_video(base, ydl)


@pytest.mark.parametrize("valid", [True, False])
def test_share_download_checks_real_file_before_completion(monkeypatch, tmp_path, valid):
    if valid and not find_ffmpeg(None):
        pytest.skip("需要 FFmpeg 读取视频尺寸")
    movie = {
        "aweme_id": "12345", "desc": "公开分享", "video": {
            "duration": 9000, "width": 1920, "height": 1080,
            "play_addr": {"url_list": ["https://aweme.snssdk.com/sample.mp4?ref=private-placeholder"]},
        },
    }
    data = {"loaderData": {"page": {"videoInfoRes": {"item_list": [movie]}}}}
    page = "window._ROUTER_DATA = " + json.dumps(data)
    monkeypatch.setattr("app.extractor.read_public_share", lambda *args: (
        "https://www.douyin.com/video/12345", page
    ))
    fixture = Path(__file__).parent / "fixtures" / "one-second.mp4"

    def save(self, info):
        target = Path(self.params["paths"]["home"]) / "video.mp4"
        target.write_bytes(fixture.read_bytes() if valid else b"<html>unavailable</html>")

    monkeypatch.setattr(_SiteDL, "process_info", save)
    app = create_app(Settings(data_dir=tmp_path), run_jobs_inline=True)
    with TestClient(app) as client:
        probe = client.post("/api/jobs", json={"input_text": "分享 https://v.douyin.com/Short/"})
        assert "private-placeholder" not in probe.text
        job = probe.json()
        assert job["qualities"] == [] and job["duration"] == 9
        url = "/api/jobs/" + job["id"]
        result = client.post(url + "/download", json={"quality": "best"}).json()
        if valid:
            assert result["status"] == "completed" and result["duration"] == 1
            assert result["selected_quality"] == "48" and result["dimensions"] == {"48": 64}
            assert result["has_audio"] and result["cover_url"]
            assert client.get(result["video_url"]).content == fixture.read_bytes()
        else:
            assert result["error_code"] == "INVALID_MEDIA" and not result["video_url"]
            assert client.get(url + "/video").status_code == 404
