import os
from pathlib import Path
import tempfile


os.environ.setdefault(
    "APP_DATA_DIR",
    str(Path(tempfile.gettempdir()) / "vidparse-pytest"),
)
