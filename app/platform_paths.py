import os
from pathlib import Path
import sys


def default_data_dir(platform: str = sys.platform) -> Path:
    if platform == "win32":
        root = Path(
            os.environ.get(
                "LOCALAPPDATA",
                Path.home() / "AppData" / "Local",
            )
        )
        return root / "VIDPARSE"
    if platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "VIDPARSE"
    root = Path(
        os.environ.get(
            "XDG_DATA_HOME",
            Path.home() / ".local" / "share",
        )
    )
    return root / "vidparse"
