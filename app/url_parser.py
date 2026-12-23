import re
from dataclasses import dataclass
from urllib.parse import parse_qs, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from app.domain import ParsedInput, Platform


@dataclass(frozen=True)
class Site:
    name: str
    description: str
    hosts: tuple[str, ...]
    extractors: tuple[str, ...]


SITES = {
    Platform.DOUYIN: Site("抖音", "视频详情、手机分享页、v.douyin.com", (
        "douyin.com", "www.douyin.com", "m.douyin.com", "v.douyin.com",
        "iesdouyin.com", "www.iesdouyin.com",
    ), ("Douyin",)),
    Platform.BILIBILI: Site("哔哩哔哩", "视频、分集、b23.tv 短链", (
        "bilibili.com", "www.bilibili.com", "m.bilibili.com", "b23.tv", "bili2233.cn",
    ), ("BiliBili", "BiliBiliBangumi")),
    Platform.X: Site("X", "x.com、twitter.com 帖子及指定片段", (
        "x.com", "www.x.com", "mobile.x.com", "m.x.com", "twitter.com",
        "www.twitter.com", "mobile.twitter.com", "m.twitter.com", "t.co",
    ), ("Twitter",)),
    Platform.YOUTUBE: Site("YouTube", "视频、Shorts、youtu.be 短链", (
        "youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com", "youtu.be",
    ), ("Youtube",)),
    Platform.XIAOHONGSHU: Site("小红书", "视频笔记、xhslink.com 和 xhslink.cn 短链", (
        "xiaohongshu.com", "www.xiaohongshu.com", "m.xiaohongshu.com",
        "xhslink.com", "www.xhslink.com", "xhslink.cn",
    ), ("XiaoHongShu",)),
    Platform.INSTAGRAM: Site("Instagram", "Reels、含视频的帖子", (
        "instagram.com", "www.instagram.com", "m.instagram.com",
    ), ("Instagram",)),
    Platform.TIKTOK: Site("TikTok", "视频和分享短链", (
        "tiktok.com", "www.tiktok.com", "m.tiktok.com", "vm.tiktok.com", "vt.tiktok.com",
    ), ("TikTok",)),
    Platform.WEIBO: Site("微博", "视频微博、微博视频号", (
        "weibo.com", "www.weibo.com", "m.weibo.cn", "video.weibo.com",
    ), ("Weibo", "WeiboVideo")),
    Platform.VIMEO: Site("Vimeo", "视频页、播放器、公开 MP4 直链", (
        "vimeo.com", "www.vimeo.com", "player.vimeo.com",
    ), ("Vimeo",)),
    Platform.REDDIT: Site("Reddit", "视频帖、站内播放器、redd.it 和 v.redd.it", (
        "reddit.com", "www.reddit.com", "old.reddit.com", "new.reddit.com", "redd.it", "v.redd.it",
    ), ("Reddit",)),
}

HOSTS = {host: site for site, spec in SITES.items() for host in spec.hosts}
SHORT_HOSTS = {
    "v.douyin.com", "b23.tv", "bili2233.cn", "xhslink.com", "www.xhslink.com", "xhslink.cn", "t.co",
    "vm.tiktok.com", "vt.tiktok.com",
}
URL_PATTERN = re.compile(r"""https?://[^\s<>"'【】《》“”‘’。，；！？、（）\u200b]+""", re.I)
VIMEO_FILE = re.compile(
    r"/(?:progressive_redirect/playback/(\d+)/rendition/(\d{2,4})p/file"
    r"|external/(\d+)\.(?:sd|hd|uhd))\.mp4"
)


class InputError(ValueError):
    def __init__(self, message: str, code: str = "BAD_SHARE"):
        super().__init__(message)
        self.code = code


def platform_for_url(url: str) -> Platform | None:
    try:
        parts = urlsplit(url)
        if parts.scheme not in ("https", "http") or parts.username is not None:
            return None
        if parts.port not in (None, 443 if parts.scheme == "https" else 80):
            return None
        return HOSTS.get(parts.hostname or "")
    except ValueError:
        return None


def is_short(url: str) -> bool:
    parts = urlsplit(url)
    return parts.hostname in SHORT_HOSTS or (
        parts.hostname == "www.tiktok.com" and parts.path.startswith("/t/")
    ) or (
        parts.hostname == "www.reddit.com" and "/s/" in parts.path
        and "/comments/" not in parts.path
    ) or (
        parts.hostname == "www.instagram.com" and parts.path.startswith("/share/")
    )


def _video_url(url: str, site: Platform) -> str:
    parts = urlsplit(url)
    host = parts.hostname
    path = parts.path.rstrip("/")
    params = parse_qs(parts.query)
    query = f"?{parts.query}" if parts.query else ""
    if "\\" in url or any(c in url for c in "\r\n\t"):
        raise InputError("链接格式有误，请重新复制分享链接")

    if host in SHORT_HOSTS:
        if site is Platform.XIAOHONGSHU and path.startswith("/m/"):
            raise InputError("这是账号主页，请从具体视频笔记中复制分享链接")
        if re.fullmatch(r"/(?:[\w-]+/)?[\w-]+", path, re.ASCII):
            return f"https://{host}{parts.path}{query}"
    elif site is Platform.DOUYIN:
        if match := re.fullmatch(r"/(?:share/)?video/(\d+)", path):
            return f"https://www.douyin.com/video/{match[1]}"
        modal = params.get("modal_id", [""])[0]
        if modal.isdigit():
            return f"https://www.douyin.com/video/{modal}"
    elif site is Platform.BILIBILI:
        path = path.replace("/s/video/", "/video/", 1)
        if re.fullmatch(r"/(?:video/(?:BV[a-zA-Z0-9]+|av\d+)|bangumi/play/ep\d+)", path, re.I):
            return f"https://www.bilibili.com{path}/{query}"
    elif site is Platform.X:
        if re.fullmatch(r"/(?:(?:i/web|[a-zA-Z0-9_]+)/status|statuses)/\d+(?:/video/[1-9]\d*)?", path):
            return f"https://x.com{path}"
        if re.fullmatch(r"/i/videos/(?:tweet/)?\d+", path):
            return "https://x.com/i/status/" + path.split("/")[-1]
    elif site is Platform.YOUTUBE:
        video_id = params.get("v", [""])[0] if path == "/watch" else ""
        if host == "youtu.be":
            video_id = path.lstrip("/")
        elif match := re.fullmatch(r"/(?:shorts|embed|live)/([\w-]+)", path):
            video_id = match[1]
        if re.fullmatch(r"[\w-]{11}", video_id, re.ASCII):
            return f"https://www.youtube.com/watch?v={video_id}"
    elif site is Platform.XIAOHONGSHU:
        if match := re.fullmatch(r"/(?:explore|discovery/item|user/profile/[\da-fA-F]+)/([\da-fA-F]+)", path):
            section = "discovery/item" if path.startswith("/discovery/") else "explore"
            return f"https://www.xiaohongshu.com/{section}/{match[1].lower()}{query}"
    elif site is Platform.INSTAGRAM:
        if re.fullmatch(r"/(?:[\w.]+/)?(?:reels?|p|tv)/[\w-]+|/share/(?:reel/)?[\w-]+", path):
            return f"https://www.instagram.com{path}/"
    elif site is Platform.TIKTOK:
        if re.fullmatch(r"/(?:(?:@[\w.-]+|share)/video/\d+|embed/\d+|t/[\w-]+)", path):
            return f"https://www.tiktok.com{path}{query}"
    elif site is Platform.WEIBO:
        if host == "m.weibo.cn" and re.fullmatch(r"/(?:status|detail)/[a-zA-Z0-9]+", path):
            return f"https://m.weibo.cn{path}"
        if re.fullmatch(r"/(?:\d+/[a-zA-Z0-9]+|tv/show/\d+:\d+)", path):
            return f"https://weibo.com{path}"
        fid = params.get("fid", [""])[0]
        if host == "video.weibo.com" and path == "/show" and re.fullmatch(r"\d+:\d+", fid):
            return f"https://weibo.com/tv/show/{fid}"
    elif site is Platform.VIMEO:
        if host == "player.vimeo.com" and VIMEO_FILE.fullmatch(path):
            return f"https://player.vimeo.com{path}{query}"
        if host == "player.vimeo.com" and re.fullmatch(r"/video/\d+", path):
            return f"https://player.vimeo.com{path}{query}"
        if re.fullmatch(r"/\d+", path):
            return f"https://player.vimeo.com/video{path}{query}"
        if re.fullmatch(r"/(?:channels/[\w-]+/)?\d+(?:/[a-zA-Z0-9]+)?", path):
            return f"https://vimeo.com{path}{query}"
    elif site is Platform.REDDIT:
        if path == "/media" and host not in {"redd.it", "v.redd.it"}:
            target = params.get("url", [""])[0]
            if platform_for_url(target) is site and urlsplit(target).hostname == "v.redd.it":
                return _video_url(target, site)
        if host == "v.redd.it":
            if match := re.fullmatch(r"/([a-zA-Z0-9]+)(?:/(?:DASH_\d+(?:\.mp4)?|DASHPlaylist\.mpd|HLSPlaylist\.m3u8))?", path):
                return f"https://v.redd.it/{match[1]}/"
            raise InputError("请复制 v.redd.it 视频链接或原帖地址")
        if match := re.fullmatch(r"/video/([a-zA-Z0-9]+)", path):
            return f"https://v.redd.it/{match[1]}/"
        if match := re.fullmatch(r"/link/[a-zA-Z0-9]+/video/([a-zA-Z0-9]+)/player", path):
            return f"https://v.redd.it/{match[1]}/"
        if host == "redd.it" and re.fullmatch(r"/[a-zA-Z0-9]+", path):
            return f"https://www.reddit.com/comments{path}/"
        if match := re.fullmatch(r"/(?:(?:r|user)/[\w-]+/)?comments/([a-zA-Z0-9]+)(?:/[^/]*)?", path):
            return f"https://www.reddit.com/comments/{match[1]}/"
        if re.fullmatch(r"/(?:r/[\w-]+/)?s/[\w-]+", path):
            return f"https://www.reddit.com{path}"
    raise InputError(f"请粘贴{SITES[site].name}的单条视频或帖子链接，主页和合集暂不支持")


def parse_input(text: str) -> ParsedInput:
    error = "未找到有效链接，请粘贴视频分享链接或文案"
    text = text.strip()
    if text.partition("/")[0].lower() in HOSTS:
        text = "https://" + text
    for match in URL_PATTERN.finditer(text):
        url = match[0].rstrip(".,;!)]}…")
        platform = platform_for_url(url)
        if platform is None:
            error = "暂不支持这个链接，请在「全部平台」查看可用链接类型"
            continue
        if platform in (Platform.DOUYIN, Platform.XIAOHONGSHU) and is_short(url) and "?" not in url:
            url = re.split(r"[\u4e00-\u9fff]", url, maxsplit=1)[0]
        try:
            return ParsedInput(_video_url(url, platform), platform)
        except InputError as exc:
            error = str(exc)
    raise InputError(error)


class _ShareRedirect(HTTPRedirectHandler):
    max_redirections = 5

    def __init__(self, platform: Platform):
        self.platform = platform

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if platform_for_url(newurl) is not self.platform:
            raise InputError("短链跳转到了其他网站，请复制原平台的视频详情链接")
        if urlsplit(newurl).path.startswith(("/login", "/passport/")):
            raise InputError("原平台要求登录，请确认作品可公开访问或导入本地视频", "LOGIN_REQUIRED")
        if urlsplit(newurl).path.startswith("/404"):
            raise InputError("这个分享链接已失效或暂时不可访问，请重新分享或复制完整作品地址")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


MOBILE_AGENT = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_4 like Mac OS X) "
    "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.4 Mobile/15E148 Safari/604.1"
)
DESKTOP_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "Chrome/131.0.0.0 Safari/537.36"
)


def read_public_share(url: str, site: Platform) -> tuple[str, str]:
    """Read the matching share layout, retaining the landing page and share parameters."""
    video_id = None if is_short(url) else urlsplit(url).path.rstrip("/").split("/")[-1]
    if site is Platform.DOUYIN and video_id:
        url = f"https://www.iesdouyin.com/share/video/{video_id}/"
    desktop = site is Platform.XIAOHONGSHU and urlsplit(url).path.startswith("/explore/")
    request = Request(url, headers={
        "User-Agent": DESKTOP_AGENT if desktop else MOBILE_AGENT,
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    })
    with build_opener(_ShareRedirect(site)).open(request, timeout=10) as response:
        final = response.geturl()
        if platform_for_url(final) is not site or is_short(final) or not urlsplit(final).path.strip("/"):
            raise InputError("该分享链接没有打开作品，请重新分享或复制完整作品地址")
        canonical = _video_url(final, site)
        if video_id and urlsplit(canonical).path.rsplit("/", 1)[-1] != video_id:
            raise InputError("作品地址已改变，请重新复制分享链接", "MEDIA_CHANGED")
        limit = 4 * 1024 * 1024
        body = response.read(limit + 1)
        if len(body) > limit:
            raise InputError("作品页面过大，请尝试复制完整视频地址")
    return canonical, body.decode("utf-8", "replace")


def resolve_share_url(url: str) -> str:
    if not is_short(url):
        return url
    site = platform_for_url(url)
    if not site:
        raise InputError("无法识别此短链")
    request = Request(url, headers={"User-Agent": DESKTOP_AGENT})
    with build_opener(_ShareRedirect(site)).open(request, timeout=10) as response:
        final = response.geturl()
    if platform_for_url(final) is not site or is_short(final):
        raise InputError("无法展开短链，请复制浏览器中打开的视频详情链接")
    return _video_url(final, site)
