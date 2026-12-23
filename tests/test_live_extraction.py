import os

import pytest

from app.extractor import YtDlpExtractor
from app.url_parser import SITES, parse_input


@pytest.mark.live
@pytest.mark.parametrize(
    ("environment_name", "expected_platform"),
    [(f"TEST_{site.value.upper()}_URL", site) for site in SITES],
)
def test_public_resource_can_be_probed(environment_name, expected_platform):
    url = os.getenv(environment_name)
    if not url:
        pytest.skip(f"未设置 {environment_name}")

    parsed = parse_input(url)
    metadata = YtDlpExtractor().probe(parsed)

    assert parsed.platform is expected_platform
    assert metadata.title
