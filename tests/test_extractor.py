from pathlib import Path

import pytest

from app.domain import ParsedInput, Platform
from app.extractor import ExtractorError, YtDlpExtractor, format_selector


class FakeYdl:
    def __init__(self, options, info):
        self.options = options
        self.info = info

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def extract_info(self, _url, download):
        if download:
            prefix = "audio" if self.options["outtmpl"]["default"].startswith("audio") else "video"
            suffix = ".m4a" if prefix == "audio" else ".mp4"
            output = Path(self.options["paths"]["home"]) / f"{prefix}{suffix}"
            output.write_bytes(b"video")
        return self.info


def test_format_selector_respects_the_requested_height_including_silent_video():
    assert format_selector("best") == "bv*+ba/b/bv"
    assert format_selector("720") == "bv*[height=720]+ba/b[height=720]/bv[height=720]"


def test_probe_maps_metadata_and_unique_qualities():
    info = {
        "title": "示例",
        "uploader": "作者",
        "duration": 12.5,
        "thumbnail": "https://i.example/cover.jpg",
        "description": "这是视频简介",
        "tags": [{"title": "教程"}, {"title": "工具"}],
        "formats": [
            {"vcodec": "avc1", "height": 720},
            {"vcodec": "avc1", "height": 1080},
            {"vcodec": "avc1", "height": 720},
            {"vcodec": "none", "height": None},
        ],
    }
    extractor = YtDlpExtractor(ydl_factory=lambda options: FakeYdl(options, info))

    metadata = extractor.probe(
        ParsedInput("https://b23.tv/abc", Platform.BILIBILI)
    )

    assert metadata.title == "示例"
    assert metadata.author == "作者"
    assert metadata.description == "这是视频简介"
    assert metadata.tags == ["教程", "工具"]
    assert metadata.qualities == [1080, 720]


@pytest.mark.parametrize("platform", [Platform.X, Platform.TIKTOK, Platform.INSTAGRAM])
def test_caption_only_posts_distinguish_body_from_generated_label(platform):
    info = {
        "title": "Post by user",
        "description": "第一行\n正文和话题 #视频",
        "formats": [{"vcodec": "avc1", "height": 720}],
    }
    extractor = YtDlpExtractor(ydl_factory=lambda options: FakeYdl(options, info))
    metadata = extractor.probe(ParsedInput("https://example.com/video", platform))
    assert metadata.title_source == "body"
    assert metadata.title == "第一行"
    assert metadata.description == info["description"]


def test_clips_inherit_the_post_caption_when_it_is_missing_from_the_entry():
    info = {
        "description": "帖子正文",
        "entries": [
            {"title": "Video 1", "formats": [{"vcodec": "avc1", "height": 720}]},
            {"title": "Video 2", "description": "单段说明", "formats": [{"vcodec": "avc1", "height": 720}]},
        ],
    }
    extractor = YtDlpExtractor(ydl_factory=lambda options: FakeYdl(options, info))
    clip = extractor.probe(ParsedInput("https://x.com/u/status/1", Platform.X))
    assert clip.title == clip.description == "帖子正文"
    assert clip.siblings[0].description == "单段说明"


def test_download_writes_video_with_task_scoped_name(tmp_path: Path):
    info = {"title": "示例", "formats": [{"ext": "mp4"}]}
    extractor = YtDlpExtractor(ydl_factory=lambda options: FakeYdl(options, info))

    path = extractor.download("https://b23.tv/abc", tmp_path)

    assert path == tmp_path / "video.mp4"


def test_download_audio_writes_audio_with_task_scoped_name(tmp_path: Path):
    info = {"title": "示例", "formats": [{"ext": "mp4"}]}
    captured = {}

    def factory(options):
        captured.update(options)
        return FakeYdl(options, info)

    extractor = YtDlpExtractor(ydl_factory=factory)

    path = extractor.download_audio("https://b23.tv/abc", tmp_path)

    assert path == tmp_path / "audio.m4a"
    assert captured["postprocessors"] == [
        {"key": "FFmpegExtractAudio", "preferredcodec": "m4a"}
    ]


def test_extract_local_audio_uses_ffmpeg_without_video_stream(tmp_path: Path):
    video_path = tmp_path / "video.mp4"
    video_path.write_bytes(b"video")
    captured = []

    def command_runner(command, **options):
        captured.extend(command)
        assert options["check"] is True
        Path(command[-1]).write_bytes(b"audio")

    extractor = YtDlpExtractor(
        ffmpeg_path="ffmpeg.exe", command_runner=command_runner
    )

    audio_path = extractor.extract_local_audio(video_path, tmp_path)

    assert audio_path == tmp_path / "audio.m4a"
    assert captured[0] == "ffmpeg.exe"
    assert "-vn" in captured
    assert captured[captured.index("-c:a") + 1] == "aac"


def test_extract_local_audio_requires_ffmpeg(tmp_path: Path):
    extractor = YtDlpExtractor(ffmpeg_path=None)

    with pytest.raises(ExtractorError) as raised:
        extractor.extract_local_audio(tmp_path / "video.mp4", tmp_path)

    assert raised.value.code == "FFMPEG_MISSING"


def test_probe_uses_cookie_snapshot_without_writing_back(tmp_path: Path):
    cookie_file = tmp_path / "cookies.txt"
    original = "# Netscape HTTP Cookie File\n.douyin.com\tTRUE\t/\tTRUE\t0\tttwid\tvalue\n"
    cookie_file.write_text(original, encoding="utf-8")
    captured = {}
    info = {"title": "示例", "formats": [{"ext": "mp4"}]}

    def factory(options):
        captured.update(options)
        snapshot = Path(options["cookiefile"])
        assert snapshot != cookie_file
        assert snapshot.read_text(encoding="utf-8") == original

        class CookieWritingYdl(FakeYdl):
            def __exit__(self, *_args):
                snapshot.write_text("changed by yt-dlp", encoding="utf-8")
                return False

        return CookieWritingYdl(options, info)

    extractor = YtDlpExtractor(cookie_file=cookie_file, ydl_factory=factory)

    extractor.probe(ParsedInput("https://v.douyin.com/abc", Platform.DOUYIN))

    assert not Path(captured["cookiefile"]).exists()
    assert cookie_file.read_text(encoding="utf-8") == original


def test_managed_cookie_is_not_used_for_bilibili(tmp_path: Path):
    cookie_file = tmp_path / "douyin-cookies.txt"
    cookie_file.write_text("# Netscape HTTP Cookie File\n", encoding="utf-8")
    captured = {}
    info = {"title": "示例", "formats": [{"ext": "mp4"}]}

    def factory(options):
        captured.update(options)
        return FakeYdl(options, info)

    extractor = YtDlpExtractor(
        cookie_file=cookie_file,
        cookie_platform=Platform.DOUYIN,
        ydl_factory=factory,
    )

    extractor.probe(ParsedInput("https://b23.tv/abc", Platform.BILIBILI))

    assert "cookiefile" not in captured


def test_inflight_cookie_snapshot_cannot_recreate_deleted_source(tmp_path: Path):
    cookie_file = tmp_path / "douyin-cookies.txt"
    cookie_file.write_text("# Netscape HTTP Cookie File\n", encoding="utf-8")
    captured_snapshot = None
    info = {"title": "示例", "formats": [{"ext": "mp4"}]}

    def factory(options):
        nonlocal captured_snapshot
        captured_snapshot = Path(options["cookiefile"])

        class DeletingSourceYdl(FakeYdl):
            def __enter__(self):
                cookie_file.unlink()
                return self

            def __exit__(self, *_args):
                captured_snapshot.write_text("old task cookies", encoding="utf-8")
                return False

        return DeletingSourceYdl(options, info)

    extractor = YtDlpExtractor(
        cookie_file=cookie_file,
        cookie_platform=Platform.DOUYIN,
        ydl_factory=factory,
    )

    extractor.probe(ParsedInput("https://v.douyin.com/abc", Platform.DOUYIN))

    assert not cookie_file.exists()
    assert captured_snapshot is not None
    assert not captured_snapshot.exists()


def test_failed_cookie_snapshot_write_is_cleaned(monkeypatch, tmp_path: Path):
    cookie_file = tmp_path / "douyin-cookies.txt"
    cookie_file.write_text("# Netscape HTTP Cookie File\n", encoding="utf-8")
    snapshot = tmp_path / ".vidparse-session-test-cookies.txt"

    class FailingTemporary:
        name = str(snapshot)

        def __enter__(self):
            snapshot.write_bytes(b"partial secret")
            return self

        def write(self, _payload):
            raise OSError("disk full")

        def __exit__(self, *_args):
            return False

    monkeypatch.setattr(
        "app.extractor.tempfile.NamedTemporaryFile",
        lambda **_kwargs: FailingTemporary(),
    )
    extractor = YtDlpExtractor(
        cookie_file=cookie_file,
        cookie_platform=Platform.DOUYIN,
    )

    with pytest.raises(OSError):
        extractor.probe(ParsedInput("https://v.douyin.com/abc", Platform.DOUYIN))

    assert not snapshot.exists()


@pytest.mark.parametrize(
    ("message", "code"),
    [
        ("Sign in to confirm your age", "LOGIN_REQUIRED"),
        ("Fresh cookies are needed", "LOGIN_REQUIRED"),
        ("ffmpeg not found", "FFMPEG_MISSING"),
        ("Unsupported URL", "UNSUPPORTED_URL"),
        ("This video is private", "RESOURCE_UNAVAILABLE"),
    ],
)
def test_error_mapping(message, code):
    error = ExtractorError.from_message(message)

    assert error.code == code
