"""Read only media published on the requested platform's public share page."""

import json
import re
from urllib.parse import urlsplit

from yt_dlp.extractor.common import InfoExtractor
from yt_dlp.utils import int_or_none, js_to_json, parse_duration

from app.url_parser import InputError, MOBILE_AGENT, VIMEO_FILE


def _state(page: str, key: str) -> dict:
    match = re.search(rf"(?:window\.)?{key}\s*=\s*(?=\{{)", page)
    if not match:
        return {}
    raw = page[match.end():].split("</script>", 1)[0]
    decoder = json.JSONDecoder()
    try:
        obj, _ = decoder.raw_decode(raw)
    except ValueError:
        # Some mobile notes use JavaScript's undefined literal. Never execute page scripts.
        try:
            obj, _ = decoder.raw_decode(js_to_json(raw))
        except ValueError:
            return {}
    return obj if isinstance(obj, dict) else {}


def _media_url(candidates, domains):
    for candidate in candidates:
        if not isinstance(candidate, str) or "\\" in candidate:
            continue
        try:
            parts = urlsplit(candidate)
            if parts.scheme not in ("http", "https") or parts.username is not None or parts.port:
                continue
            host = parts.hostname or ""
            if any(host == name or host.endswith("." + name) for name in domains):
                return parts._replace(scheme="https").geturl()
        except ValueError:
            continue
    return None


def _headers(referer):
    return {"User-Agent": MOBILE_AGENT, "Referer": referer}


def douyin_video(page: str, video_id: str) -> dict | None:
    data = _state(page, "_ROUTER_DATA")
    for route in (data.get("loaderData") or {}).values():
        if not isinstance(route, dict):
            continue
        details = route.get("videoInfoRes") or {}
        for item in details.get("item_list") or []:
            if str(item.get("aweme_id")) != video_id:
                continue
            video = item.get("video") or {}
            if item.get("images") and not video.get("play_addr"):
                raise InputError("这是图文作品，请复制含视频的作品链接", "NO_VIDEO")
            if (item.get("video_control") or {}).get("allow_download") is False:
                raise InputError("作者未开放下载，请在原平台观看", "ACCESS_RESTRICTED")
            address = video.get("play_addr") or {}
            media = _media_url(address.get("url_list") or [], (
                "aweme.snssdk.com", "douyinvod.com", "douyincdn.com", "iesdouyin.com",
            ))
            if not media:
                return None
            desc = (item.get("desc") or "").strip()
            # The share file can be smaller than video.width/height. Keep its actual URL.
            return {
                "id": video_id,
                "title": item.get("title") or (desc.splitlines()[0] if desc else f"抖音视频 {video_id}"),
                "vidparse_title_source": "platform" if item.get("title") else "body" if desc else "unavailable",
                "description": desc,
                "uploader": (item.get("author") or {}).get("nickname"),
                "duration": (int_or_none(video.get("duration")) or 0) / 1000 or None,
                "thumbnail": next(iter((video.get("cover") or {}).get("url_list") or []), None),
                "http_headers": _headers("https://www.iesdouyin.com/"),
                "formats": [{"url": media, "format_id": "share", "ext": "mp4"}],
            }
    return None


def xhs_video(page: str, note_id: str) -> dict | None:
    data = _state(page, "__INITIAL_STATE__")
    mobile = (data.get("noteData") or {}).get("data") or {}
    detail = ((data.get("note") or {}).get("noteDetailMap") or {}).get(note_id) or {}
    note = mobile.get("noteData") or detail.get("note") or {}
    if not note or note.get("noteId") != note_id:
        return None
    if note.get("type") == "normal":
        raise InputError("这是图文笔记，请复制视频笔记的分享链接", "NO_VIDEO")
    media = (note.get("video") or {}).get("media") or {}
    details = media.get("video") or {}
    if details.get("drmType") not in (None, 0, "0", ""):
        raise InputError("这条笔记的视频受版权保护，无法下载", "PROTECTED")
    formats = []
    # Stream duration is in milliseconds. The video's fallback duration is whole seconds.
    duration_ms = None
    for codec, variants in (media.get("stream") or {}).items():
        for variant in variants or []:
            if not isinstance(variant, dict):
                continue
            url = _media_url(
                [variant.get("masterUrl"), *(variant.get("backupUrls") or [])],
                ("xhscdn.com",),
            )
            if not url:
                continue
            duration_ms = duration_ms or int_or_none(variant.get("duration"))
            formats.append({
                "url": url, "ext": "mp4", "format_id": f"{codec}-{len(formats)}",
                "width": int_or_none(variant.get("width")),
                "height": int_or_none(variant.get("height")),
                "vcodec": variant.get("videoCodec") or codec,
                "acodec": variant.get("audioCodec"),
                "filesize": int_or_none(variant.get("size")),
            })
    if not formats:
        return None
    author = note.get("user") or {}
    desc = (note.get("desc") or "").strip()
    cover = next(iter(note.get("imageList") or []), {}) or {}
    return {
        "id": note_id, "description": desc,
        "title": note.get("title") or (desc.splitlines() or [""])[0] or f"小红书视频 {note_id}",
        "vidparse_title_source": "platform" if note.get("title") else "body" if desc else "unavailable",
        "uploader": author.get("nickName") or author.get("nickname"),
        "duration": duration_ms / 1000 if duration_ms else int_or_none(details.get("duration")),
        "thumbnail": cover.get("urlDefault") or cover.get("url") or cover.get("urlPre"),
        "http_headers": _headers("https://www.xiaohongshu.com/"),
        "_format_sort_fields": ("res", "vcodec:h264"),
        "formats": formats,
    }


def reddit_video(url: str, downloader) -> dict:
    video_id = urlsplit(url).path.strip("/")
    manifest = f"https://v.redd.it/{video_id}/DASHPlaylist.mpd"
    ie = InfoExtractor(downloader)
    doc = ie._download_xml(manifest, video_id)
    if doc.find(".//{*}ContentProtection") is not None:
        raise InputError("该视频受版权保护，无法下载", "PROTECTED")
    formats = ie._parse_mpd_formats(doc, mpd_base_url=url, mpd_url=manifest)
    return {
        "id": video_id, "title": f"Reddit 视频 {video_id}",
        "vidparse_title_source": "unavailable",
        "duration": parse_duration(doc.get("mediaPresentationDuration")),
        "formats": [fmt for fmt in formats if _media_url([fmt.get("url")], ("v.redd.it",))],
    }


def vimeo_direct(url: str) -> dict | None:
    parts = urlsplit(url)
    match = VIMEO_FILE.fullmatch(parts.path)
    if parts.hostname != "player.vimeo.com" or not match:
        return None
    progressive, height, external = match.groups()
    video_id = progressive or external
    return {
        "id": video_id, "title": f"Vimeo 视频 {video_id}",
        "vidparse_title_source": "unavailable",
        "formats": [{
            "url": url, "ext": "mp4", "format_id": "file", "height": int_or_none(height),
        }],
    }
