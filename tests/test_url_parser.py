import pytest

from app.domain import Platform
from app.url_parser import InputError, parse_input


@pytest.mark.parametrize(
    ("text", "url", "platform"),
    [
        (
            "复制打开抖音 https://v.douyin.com/AbCd123/ 观看视频",
            "https://v.douyin.com/AbCd123/",
            Platform.DOUYIN,
        ),
        (
            "【示例视频】https://www.bilibili.com/video/BV1xx411c7mD/?share_source=copy_web",
            "https://www.bilibili.com/video/BV1xx411c7mD/?share_source=copy_web",
            Platform.BILIBILI,
        ),
        ("https://b23.tv/abc123", "https://b23.tv/abc123", Platform.BILIBILI),
    ],
)
def test_parse_supported_share_text(text, url, platform):
    parsed = parse_input(text)

    assert parsed.url == url
    assert parsed.platform is platform


@pytest.mark.parametrize(
    "text",
    [
        "没有链接",
        "https://example.com/video/1",
        "https://www.bilibili.com.evil.example/video/BV1xx411c7mD",
        "file:///C:/secret.txt",
    ],
)
def test_reject_invalid_or_unsupported_input(text):
    with pytest.raises(InputError):
        parse_input(text)
