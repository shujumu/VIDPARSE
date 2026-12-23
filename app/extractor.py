from collections.abc import Callable
from contextlib import contextmanager
from copy import deepcopy
from dataclasses import replace
import logging
import os
from pathlib import Path
import subprocess
import tempfile
from threading import Lock
from time import monotonic
from typing import Any
from urllib.error import HTTPError
from urllib.parse import urlsplit

from yt_dlp import YoutubeDL
from yt_dlp.networking import Request
from yt_dlp.networking.exceptions import RequestError
from yt_dlp.utils import DownloadError
from yt_dlp.utils import ExtractorError as UpstreamError

from app.domain import MediaMetadata, ParsedInput, Platform
from app.public_media import douyin_video, reddit_video, vimeo_direct, xhs_video
from app.url_parser import InputError, SITES, is_short, platform_for_url, read_public_share, resolve_share_url


# Raw errors may contain signed media URLs. Only surface mapped messages.
_silent = logging.getLogger("vidparse.ytdlp")
_silent.disabled = True


class _SiteDL(YoutubeDL):
    public_share: dict | None = None

    def extract_info(self, url, download=True, *args, **kwargs):
        site = platform_for_url(url)
        if site is None:
            raise ExtractorError("NO_VIDEO", "帖子没有站内视频，请直接粘贴原视频链接")
        info = None
        try:
            if site in (Platform.DOUYIN, Platform.XIAOHONGSHU):
                if download and self.public_share:
                    return self.process_ie_result(deepcopy(self.public_share), download=True)
                try:
                    resolved, page = read_public_share(url, site)
                except OSError:
                    if is_short(url):
                        raise
                    # The standard extractor may still support a full desktop link.
                    resolved, page = url, ""
                video_id = urlsplit(resolved).path.rstrip("/").split("/")[-1]
                parser = douyin_video if site is Platform.DOUYIN else xhs_video
                info = parser(page, video_id)
                url = resolved
            else:
                url = resolve_share_url(url)
                if site is Platform.REDDIT and urlsplit(url).hostname == "v.redd.it":
                    info = reddit_video(url, self)
                elif site is Platform.VIMEO:
                    info = vimeo_direct(url)
                    if info and not download:
                        with self.urlopen(Request(url, headers={"Range": "bytes=0-15"})) as response:
                            if response.read(16)[4:8] != b"ftyp":
                                raise InputError("Vimeo 未返回 MP4 文件，请重新复制有效的文件链接", "INVALID_MEDIA")
            if info:
                info.update(webpage_url=url, extractor=site.value, extractor_key=SITES[site].extractors[0])
                if not download and site in (Platform.DOUYIN, Platform.XIAOHONGSHU):
                    self.public_share = deepcopy(info)
                return self.process_ie_result(info, download=download)
        except InputError as exc:
            raise ExtractorError(exc.code, str(exc)) from exc
        except (HTTPError, RequestError, UpstreamError) as exc:
            raise ExtractorError.from_message(str(exc)) from exc
        except OSError as exc:
            raise ExtractorError("SHORT_LINK_FAILED", "短链暂时无法打开，请粘贴视频详情页链接") from exc
        return super().extract_info(url, download, *args, **kwargs)


def format_selector(quality: str) -> str:
    if quality == "best":
        return "bv*+ba/b/bv"
    height = int(quality)
    return f"bv*[height={height}]+ba/b[height={height}]/bv[height={height}]"


class ExtractorError(RuntimeError):
    def __init__(self, code: str, user_message: str):
        super().__init__(user_message)
        self.code = code
        self.user_message = user_message

    @classmethod
    def from_message(cls, message: str) -> "ExtractorError":
        lowered = message.lower()
        if any(token in lowered for token in ("no video", "not a video", "no suitable extractor", "no media", "no formats")):
            return cls("NO_VIDEO", "没有找到可下载的视频，请确认这是含视频的公开作品")
        if "error 429" in lowered or "too many requests" in lowered or "rate limit" in lowered:
            return cls("RATE_LIMITED", "平台暂时限制了访问频率，请稍后重试")
        if any(token in lowered for token in ("drm protected", "drm-protected", "protected by drm")):
            return cls("PROTECTED", "该视频受数字版权保护，无法提取")
        if "tls fingerprint" in lowered or "embed-only" in lowered:
            return cls("ACCESS_RESTRICTED", "平台限制了直接访问，请在原页面查看或导入本地视频")
        if "error 404" in lowered or "error 410" in lowered:
            return cls("RESOURCE_UNAVAILABLE", "链接已失效或内容已删除，请确认原视频仍可访问")
        if ("geo" in lowered and "restrict" in lowered) or "your country" in lowered:
            return cls("GEO_RESTRICTED", "当前地区无法访问该视频")
        if any(token in lowered for token in ("error 401", "sign in", "cookies", "login", "log in", "logged-in", "authentication is required")):
            return cls("LOGIN_REQUIRED", "该资源需要登录或当前不可公开访问")
        if "ffmpeg" in lowered and (
            "not found" in lowered or "not installed" in lowered
        ):
            return cls("FFMPEG_MISSING", "未找到 FFmpeg，无法完成音视频合并")
        if "requested format" in lowered:
            return cls("FORMAT_UNAVAILABLE", "该画质暂时不可用，请选择其他画质或重新解析")
        if any(token in lowered for token in ("timed out", "timeout", "connection", "name resolution", "network is unreachable")):
            return cls("NETWORK", "连接平台失败，请检查本机网络后重试")
        if any(token in lowered for token in ("error 403", "forbidden", "blocked", "unexpected response", "failed to parse", "challenge")):
            return cls("ACCESS_RESTRICTED", "平台暂时限制了访问，请在浏览器确认链接可打开，或导入本地视频")
        if "unsupported url" in lowered:
            return cls("UNSUPPORTED_URL", "当前解析器不支持该链接")
        if "unavailable" in lowered or "private" in lowered or "not available" in lowered or "removed" in lowered:
            return cls("RESOURCE_UNAVAILABLE", "视频已失效、私密或不可访问")
        return cls("EXTRACTION_FAILED", "视频解析失败，平台规则可能已变化")


def _reject_live(info, *, incomplete=False):
    if info.get("is_live") or info.get("live_status") in {"is_live", "is_upcoming"}:
        raise ExtractorError("LIVE_VIDEO", "暂不支持直播，请在直播结束后使用回放链接")


def _media_formats(info):
    return [
        item for item in info.get("formats") or []
        if item.get("ext") not in {"jpg", "jpeg", "webp", "png", "mhtml", "avif", "gif"}
        and not item.get("has_drm")
    ]


def _video_formats(info):
    return [
        item for item in _media_formats(info)
        if item.get("vcodec") != "none" and (
            item.get("height") or item.get("width") or item.get("vcodec")
            or item.get("ext") in {"mp4", "webm", "mov", "mkv"}
        )
    ]


def _metadata(info, platform: Platform, post=None) -> MediaMetadata:
    post = post or {}
    description = info.get("description") or post.get("description")
    title = (info.get("title") or "").strip()
    source = info.get("vidparse_title_source")
    # These extractors can invent a short label from the account name or caption.
    if not source and platform in {Platform.X, Platform.TIKTOK, Platform.INSTAGRAM}:
        caption = (description or "").strip()
        if caption:
            title = caption.splitlines()[0]
        source = "body" if caption else "unavailable"
    dimensions = {}
    codecs = {item.get("acodec") for item in _media_formats(info)}
    for fmt in _video_formats(info):
        height = fmt.get("height")
        if height:
            key = str(int(height))
            dimensions[key] = max(int(fmt.get("width") or 0), dimensions.get(key, 0))
    return MediaMetadata(
        title=title or "未命名视频",
        title_source=source or ("platform" if title else "unavailable"),
        author=info.get("uploader") or info.get("creator") or info.get("channel") or post.get("uploader"),
        duration=info.get("duration"),
        thumbnail_url=info.get("thumbnail"),
        qualities=sorted(map(int, dimensions), reverse=True),
        description=description,
        tags=[
            value for item in info.get("tags") or post.get("tags") or []
            if (value := item.get("title") if isinstance(item, dict) else str(item))
        ],
        dimensions=dimensions,
        has_audio=False if codecs == {"none"} else True if codecs - {None, "none"} else None,
    )


class YtDlpExtractor:
    def __init__(
        self,
        ffmpeg_path: str | None = None,
        cookie_file: Path | None = None,
        cookie_platform: Platform | None = None,
        ydl_factory: Callable[[dict[str, Any]], Any] = _SiteDL,
        command_runner: Callable[..., Any] = subprocess.run,
    ):
        self.ffmpeg_path = ffmpeg_path
        self._cookie_source = (cookie_file, cookie_platform)
        self.ydl_factory = ydl_factory
        self.command_runner = command_runner
        self._shares: dict[tuple[str, str], tuple[float, dict]] = {}
        self._share_lock = Lock()

    def _public_share(self, url: str, media_id: str, info: dict | None = None) -> dict | None:
        # A second visit to the short URL can expire or redirect elsewhere. Only keep
        # the public formats in this process for the immediate download.
        with self._share_lock:
            now = monotonic()
            while self._shares:
                oldest = next(iter(self._shares))
                if self._shares[oldest][0] > now:
                    break
                del self._shares[oldest]
            key = (url, media_id)
            if info is not None:
                self._shares.pop(key, None)
                if len(self._shares) >= 16:
                    del self._shares[next(iter(self._shares))]
                self._shares[key] = (now + 180, info)
            return self._shares.get(key, (0, None))[1]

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
            "socket_timeout": 15,
            "retries": 2,
            "extractor_retries": 1,
            "fragment_retries": 2,
            "skip_unavailable_fragments": False,
            "logger": _silent,
            "cachedir": False,
            "js_runtimes": {"deno": {}, "node": {}},
            "match_filter": _reject_live,
        }
        if self.ffmpeg_path:
            options["ffmpeg_location"] = self.ffmpeg_path
        return options

    @contextmanager
    def _options(self, platform: Platform | None):
        options = self._base_options()
        if platform not in SITES:
            raise ExtractorError("UNSUPPORTED_URL", "请使用支持的平台链接")
        options["allowed_extractors"] = [name.lower() for name in SITES[platform].extractors]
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
                multiple = parsed.platform in {Platform.X, Platform.INSTAGRAM, Platform.WEIBO}
                options = {
                    **base_options, "skip_download": True,
                    "playlist_items": "1:10" if multiple else "1",
                }
                with self.ydl_factory(options) as ydl:
                    info = ydl.extract_info(parsed.url, download=False)
                    if isinstance(ydl, _SiteDL) and ydl.public_share:
                        self._public_share(parsed.url, ydl.public_share["id"], ydl.public_share)
        except DownloadError as exc:
            error = ExtractorError.from_message(str(exc))
            if parsed.platform is Platform.REDDIT and error.code in {"LOGIN_REQUIRED", "ACCESS_RESTRICTED"}:
                raise ExtractorError(error.code, "Reddit 限制了原帖访问，请粘贴 v.redd.it 视频直链或导入本地视频") from exc
            raise error from exc

        if info and "entries" in info:
            clips = []
            for position, entry in enumerate(info.get("entries") or [], 1):
                if not entry or not _video_formats(entry):
                    continue
                clip = _metadata(entry, parsed.platform, info)
                clips.append(replace(
                    clip,
                    entry_index=entry.get("playlist_index") or position,
                    media_id=str(entry.get("id") or "") or None,
                ))
            if not clips:
                raise ExtractorError("NO_VIDEO", "该帖子中没有可以保存的视频")
            return replace(clips[0], siblings=clips[1:])
        if not info or info.get("vcodec") == "none" or not _video_formats(info):
            raise ExtractorError("NO_VIDEO", "没有找到视频画面，请检查链接是否仅含图片或音频")
        metadata = _metadata(info, parsed.platform)
        if parsed.platform in {Platform.DOUYIN, Platform.XIAOHONGSHU, Platform.REDDIT, Platform.VIMEO} and info.get("id"):
            return replace(metadata, media_id=str(info["id"]))
        return metadata

    def download(
        self, url: str, job_dir: Path, quality: str = "best", *,
        entry_index: int | None = None, media_id: str | None = None,
    ) -> Path:
        return self._download(url, job_dir, quality, entry_index, media_id)

    def download_audio(
        self, url: str, job_dir: Path, *,
        entry_index: int | None = None, media_id: str | None = None,
    ) -> Path:
        return self._download(url, job_dir, None, entry_index, media_id)

    def _download(self, url, job_dir, quality, entry_index, media_id) -> Path:
        platform = platform_for_url(url)
        audio = quality is None
        prefix = "audio" if audio else "video"
        selector = "ba/b" if audio else format_selector(quality)
        if platform is Platform.X and not audio:
            height = "" if quality == "best" else f"[height={int(quality)}]"
            selector = f"b[protocol=https][ext=mp4]{height}/{selector}"

        def match(info, *, incomplete=False):
            if media_id and not incomplete and str(info.get("id")) != media_id:
                raise ExtractorError("MEDIA_CHANGED", "帖子中的视频已变更，请重新解析后选择")
            return _reject_live(info, incomplete=incomplete)

        try:
            with self._options(platform) as base_options:
                options = {
                    **base_options,
                    "format": selector,
                    "playlist_items": str(entry_index or 1),
                    "match_filter": match,
                    "paths": {"home": str(job_dir)},
                    "outtmpl": {"default": prefix + ".%(ext)s"},
                    "overwrites": True,
                    "continuedl": False,
                }
                if audio:
                    options["postprocessors"] = [
                        {"key": "FFmpegExtractAudio", "preferredcodec": "m4a"}
                    ]
                else:
                    options["merge_output_format"] = "mp4"
                with self.ydl_factory(options) as ydl:
                    if media_id and isinstance(ydl, _SiteDL) and platform in (Platform.DOUYIN, Platform.XIAOHONGSHU):
                        ydl.public_share = self._public_share(url, media_id)
                    ydl.extract_info(url, download=True)
        except DownloadError as exc:
            if media_id and platform in (Platform.DOUYIN, Platform.XIAOHONGSHU):
                with self._share_lock:
                    self._shares.pop((url, media_id), None)
            raise ExtractorError.from_message(str(exc)) from exc

        suffixes = (".m4a", ".mp3", ".webm", ".opus") if audio else (".mp4", ".webm", ".mkv", ".mov")
        for suffix in suffixes:
            path = job_dir / (prefix + suffix)
            if path.is_file() and path.stat().st_size:
                return path
        raise ExtractorError("OUTPUT_MISSING", "未找到完整的媒体文件，请重新解析后重试")

    def extract_local_audio(self, video_path: Path, job_dir: Path) -> Path:
        if not self.ffmpeg_path:
            raise ExtractorError(
                "FFMPEG_MISSING", "未找到 FFmpeg，无法提取本地视频音频"
            )
        audio_path = job_dir / "audio.m4a"
        command = [
            self.ffmpeg_path,
            "-nostdin",
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-protocol_whitelist",
            "file,pipe",
            "-i",
            str(video_path),
            "-vn",
            "-c:a",
            "aac",
            str(audio_path),
        ]
        try:
            self.command_runner(
                command, check=True, capture_output=True,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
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
                for path in sorted(job_dir.glob("cover.*"))
                if path.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}
            ),
            None,
        )
