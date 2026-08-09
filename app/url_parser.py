import re
from urllib.parse import urlsplit

from app.domain import ParsedInput, Platform


URL_PATTERN = re.compile(r"https?://[^\s<>\"']+", re.IGNORECASE)


class InputError(ValueError):
    pass


def _is_host(host: str, allowed: tuple[str, ...]) -> bool:
    normalized = host.lower().rstrip(".")
    return any(
        normalized == item or normalized.endswith(f".{item}") for item in allowed
    )


def parse_input(text: str) -> ParsedInput:
    match = URL_PATTERN.search(text.strip())
    if not match:
        raise InputError("未找到有效的 http 或 https 链接")

    url = match.group(0).rstrip("。；，,;！!）)")
    host = urlsplit(url).hostname or ""

    if _is_host(host, ("douyin.com", "iesdouyin.com")):
        platform = Platform.DOUYIN
    elif _is_host(host, ("bilibili.com", "b23.tv")):
        platform = Platform.BILIBILI
    else:
        raise InputError("当前仅支持抖音和 B 站公开链接")

    return ParsedInput(url=url, platform=platform)
