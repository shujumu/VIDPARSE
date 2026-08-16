from collections.abc import Callable
from contextlib import contextmanager
import os
from pathlib import Path
import subprocess
import tempfile
from typing import Any
from urllib.parse import urlsplit

from yt_dlp import YoutubeDL
from yt_dlp.utils import DownloadError

from app.domain import MediaMetadata, ParsedInput, Platform


def format_selector(quality: str) -> str:
    if quality == "best":
        return "bv*+ba/b"
    height = int(quality)
    return f"bv*[height<={height}]+ba/b[height<={height}]"


class ExtractorError(RuntimeError):
    def __init__(self, code: str, user_message: str):
        super().__init__(user_message)
        self.code = code
        self.user_message = user_message

    @classmethod
    def from_message(cls, message: str) -> "ExtractorError":
        lowered = message.lower()
        if "sign in" in lowered or "cookies" in lowered or "login" in lowered:
            return cls("LOGIN_REQUIRED", "该资源需要登录或当前不可公开访问")
        if "ffmpeg" in lowered and (
            "not found" in lowered or "not installed" in lowered
        ):
            return cls("FFMPEG_MISSING", "未找到 FFmpeg，无法完成音视频合并")
        if "unsupported url" in lowered:
            return cls("UNSUPPORTED_URL", "当前解析器不支持该链接")
        if "unavailable" in lowered or "private" in lowered:
            return cls("RESOURCE_UNAVAILABLE", "视频已失效、私密或不可访问")
        return cls("EXTRACTION_FAILED", "视频解析失败，平台规则可能已变化")


class YtDlpExtractor:
    def __init__(
        self,
        ffmpeg_path: str | None = None,
        cookie_file: Path | None = None,
        cookie_platform: Platform | None = None,
        ydl_factory: Callable[[dict[str, Any]], Any] = YoutubeDL,
        command_runner: Callable[..., Any] = subprocess.run,
    ):
        self.ffmpeg_path = ffmpeg_path
        self._cookie_source = (cookie_file, cookie_platform)
        self.ydl_factory = ydl_factory
        self.command_runner = command_runner

    @property
    def cookie_file(self) -> Path | None:
        return self._cookie_source[0]

    @property
    def cookie_platform(self) -> Platform | None:
        return self._cookie_source[1]

    def set_cookie_file(
        self, path: Path | None, platform: Platform | None = None
    ) -> None:
        self._cookie_source = (path, platform)

    def _base_options(self) -> dict[str, Any]:
        options: dict[str, Any] = {
            "quiet": True,
            "no_warnings": True,
            "noplaylist": True,
            "socket_timeout": 20,
        }
        if self.ffmpeg_path:
            options["ffmpeg_location"] = self.ffmpeg_path
        return options

    @staticmethod
    def _platform_for_url(url: str) -> Platform | None:
        host = (urlsplit(url).hostname or "").lower().rstrip(".")
        if host == "douyin.com" or host.endswith(".douyin.com"):
            return Platform.DOUYIN
        if host == "iesdouyin.com" or host.endswith(".iesdouyin.com"):
            return Platform.DOUYIN
        if host in {"b23.tv", "bilibili.com"} or host.endswith(".bilibili.com"):
            return Platform.BILIBILI
        return None

    @contextmanager
    def _options(self, platform: Platform | None):
        options = self._base_options()
        source, restricted_platform = self._cookie_source
        if source is None or (
            restricted_platform is not None and restricted_platform is not platform
        ):
            yield options
            return

        try:
            payload = source.read_bytes()
        except FileNotFoundError:
            yield options
            return

        directory = source.parent if restricted_platform is not None else None
        snapshot = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="wb",
                dir=directory,
                prefix=".vidparse-session-",
                suffix="-cookies.txt",
                delete=False,
            ) as output:
                snapshot = Path(output.name)
                output.write(payload)
            os.chmod(snapshot, 0o600)
            options["cookiefile"] = str(snapshot)
            yield options
        finally:
            if snapshot is not None:
                snapshot.unlink(missing_ok=True)

    def probe(self, parsed: ParsedInput) -> MediaMetadata:
        try:
            with self._options(parsed.platform) as base_options:
                options = {**base_options, "skip_download": True}
                with self.ydl_factory(options) as ydl:
                    info = ydl.extract_info(parsed.url, download=False)
        except DownloadError as exc:
            raise ExtractorError.from_message(str(exc)) from exc

        qualities = sorted(
            {
                int(item["height"])
                for item in info.get("formats", [])
                if item.get("vcodec") not in (None, "none") and item.get("height")
            },
            reverse=True,
        )
        return MediaMetadata(
            title=info.get("title") or "未命名视频",
            author=info.get("uploader") or info.get("creator"),
            duration=info.get("duration"),
            thumbnail_url=info.get("thumbnail"),
            qualities=qualities,
            description=info.get("description"),
            tags=[
                value
                for item in info.get("tags") or []
                if (value := item.get("title") if isinstance(item, dict) else str(item))
            ],
        )

    def download(self, url: str, job_dir: Path, quality: str = "best") -> Path:
        try:
            with self._options(self._platform_for_url(url)) as base_options:
                options = {
                    **base_options,
                    "format": format_selector(quality),
                    "merge_output_format": "mp4",
                    "paths": {"home": str(job_dir)},
                    "outtmpl": {"default": "video.%(ext)s"},
                    "writethumbnail": True,
                    "overwrites": True,
                }
                with self.ydl_factory(options) as ydl:
                    ydl.extract_info(url, download=True)
        except DownloadError as exc:
            raise ExtractorError.from_message(str(exc)) from exc

        candidates = sorted(job_dir.glob("video.*"))
        video = next(
            (
                path
                for path in candidates
                if path.suffix.lower() in {".mp4", ".webm", ".mkv"}
            ),
            None,
        )
        if video is None:
            raise ExtractorError("OUTPUT_MISSING", "下载完成但未找到可播放文件")
        return video

    def download_audio(self, url: str, job_dir: Path) -> Path:
        try:
            with self._options(self._platform_for_url(url)) as base_options:
                options = {
                    **base_options,
                    "format": "ba/b",
                    "paths": {"home": str(job_dir)},
                    "outtmpl": {"default": "audio.%(ext)s"},
                    "postprocessors": [
                        {"key": "FFmpegExtractAudio", "preferredcodec": "m4a"}
                    ],
                    "overwrites": True,
                }
                with self.ydl_factory(options) as ydl:
                    ydl.extract_info(url, download=True)
        except DownloadError as exc:
            raise ExtractorError.from_message(str(exc)) from exc

        audio = next(
            (
                path
                for path in sorted(job_dir.glob("audio.*"))
                if path.suffix.lower() in {".m4a", ".mp3", ".webm", ".opus"}
            ),
            None,
        )
        if audio is None:
            raise ExtractorError("OUTPUT_MISSING", "下载完成但未找到音频文件")
        return audio

    def extract_local_audio(self, video_path: Path, job_dir: Path) -> Path:
        if not self.ffmpeg_path:
            raise ExtractorError(
                "FFMPEG_MISSING", "未找到 FFmpeg，无法提取本地视频音频"
            )
        audio_path = job_dir / "audio.m4a"
        command = [
            self.ffmpeg_path,
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-i",
            str(video_path),
            "-vn",
            "-c:a",
            "aac",
            str(audio_path),
        ]
        try:
            self.command_runner(command, check=True, capture_output=True)
        except (OSError, subprocess.CalledProcessError) as exc:
            raise ExtractorError(
                "AUDIO_EXTRACTION_FAILED", "本地视频音频提取失败"
            ) from exc
        if not audio_path.is_file():
            raise ExtractorError(
                "OUTPUT_MISSING", "音频提取完成但未找到输出文件"
            )
        return audio_path

    @staticmethod
    def find_cover(job_dir: Path) -> Path | None:
        return next(
            (
                path
                for path in sorted(job_dir.glob("video.*"))
                if path.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}
            ),
            None,
        )
