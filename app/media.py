"""Small, job-local cover images. Never fetch a URL supplied directly by the browser."""

from dataclasses import dataclass
from http.client import HTTPException
from pathlib import Path
import re
import subprocess
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from app.domain import Platform


_COVER_HOSTS = {
    Platform.X: ("twimg.com",),
    Platform.YOUTUBE: ("ytimg.com", "ggpht.com"),
    Platform.BILIBILI: ("hdslb.com", "biliimg.com"),
    Platform.DOUYIN: ("douyinpic.com", "douyincdn.com", "byteimg.com", "douyin.com"),
    Platform.XIAOHONGSHU: ("xhscdn.com",),
    Platform.INSTAGRAM: ("cdninstagram.com", "fbcdn.net"),
    Platform.TIKTOK: ("tiktokcdn.com", "tiktokcdn-us.com", "tiktokcdn-eu.com", "tiktokcdn-eu.net"),
    Platform.WEIBO: ("sinaimg.cn", "weibocdn.com"),
    Platform.VIMEO: ("vimeocdn.com",),
    Platform.REDDIT: ("redd.it", "redditmedia.com"),
}
_COVER_LIMIT = 6 * 1024 * 1024


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def cache_cover(url: str | None, platform: Platform, directory: Path) -> Path | None:
    if not url:
        return None
    try:
        parts = urlsplit(url)
        host = parts.hostname or ""
        if (
            parts.scheme not in {"http", "https"} or parts.username is not None
            or parts.port not in (None, 80, 443)
            or not any(host == h or host.endswith("." + h) for h in _COVER_HOSTS.get(platform, ()))
        ):
            return None
        headers = {"User-Agent": "Mozilla/5.0", "Accept": "image/jpeg,image/png,image/webp"}
        if platform is Platform.BILIBILI:
            headers["Referer"] = "https://www.bilibili.com/"
        request = Request(parts._replace(scheme="https").geturl(), headers=headers)
        with build_opener(_NoRedirect()).open(request, timeout=4) as response:
            data = response.read(_COVER_LIMIT + 1)
        if len(data) > _COVER_LIMIT:
            return None
        if data.startswith(b"\xff\xd8\xff"):
            suffix = ".jpg"
        elif data.startswith(b"\x89PNG\r\n\x1a\n"):
            suffix = ".png"
        elif data.startswith(b"RIFF") and data[8:12] == b"WEBP":
            suffix = ".webp"
        else:
            return None
        path = directory / ("cover" + suffix)
        path.write_bytes(data)
        return path
    except (HTTPException, OSError, ValueError):
        return None


@dataclass(frozen=True)
class LocalMedia:
    cover: Path | None = None
    duration: float | None = None
    has_audio: bool | None = None
    width: int | None = None
    height: int | None = None


def local_preview(
    ffmpeg: str | None, source: Path, *, validate: bool = False, make_cover: bool = True
) -> LocalMedia:
    """Use the bundled FFmpeg executable, without requiring a separate ffprobe."""
    if validate:
        with source.open("rb") as stream:
            header = stream.read(12)
        if source.suffix in {".mkv", ".webm"}:
            valid = header.startswith(b"\x1a\x45\xdf\xa3")
        else:
            valid = header[4:8] in {b"ftyp", b"moov", b"wide", b"mdat", b"free", b"skip"}
        if not valid:
            raise ValueError("文件内容与视频格式不符，请重新选择视频")
    if not ffmpeg:
        return LocalMedia()
    cover = source.with_name("preview.jpg")
    output = (
        ["-vf", "scale='min(iw,960)':-2", "-q:v", "3", str(cover)]
        if make_cover else ["-c:v", "copy", "-f", "null", "-"]
    )
    try:
        result = subprocess.run(
            [
                ffmpeg, "-nostdin", "-hide_banner", "-y",
                "-protocol_whitelist", "file,pipe", "-format_whitelist", "mov,matroska,webm",
                "-i", str(source), "-map", "0:V:0", "-frames:v", "1", "-an",
                *output,
            ],
            capture_output=True, timeout=15,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.SubprocessError) as exc:
        if validate:
            raise ValueError("视频检查失败，请确认 FFmpeg 可用并重试") from exc
        return LocalMedia()
    if validate and (result.returncode or b"Video:" not in result.stderr or b"matches no streams" in result.stderr):
        raise ValueError("没有读到视频画面，请确认文件完整且包含视频轨道")
    match = re.search(rb"Duration: (\d+):(\d+):([\d.]+)", result.stderr)
    duration = None
    if match:
        duration = int(match[1]) * 3600 + int(match[2]) * 60 + float(match[3])
    streams = result.stderr.split(b"Stream mapping:", 1)[0]
    size = re.search(rb"Stream #0:[^\n]*?Video: [^\n]*? (\d{2,5})x(\d{2,5})\b", streams)
    return LocalMedia(
        cover if make_cover and cover.is_file() else None, duration,
        b"Audio:" in streams if b"Video:" in streams else None,
        int(size[1]) if size else None, int(size[2]) if size else None,
    )
