from dataclasses import dataclass
import os
from pathlib import Path
import shutil
import sys

from app.platform_paths import default_data_dir


@dataclass(frozen=True)
class Settings:
    data_dir: Path = Path("data")
    host: str = "127.0.0.1"
    port: int = 8001
    max_workers: int = 2
    job_ttl_hours: int = 168
    max_upload_bytes: int = 500 * 1024 * 1024
    ffmpeg_path: str | None = None
    cookies_file: Path | None = None
    whisper_model_dir: Path = Path("data/models")
    whisper_model_name: str = "large-v3-turbo"

    @property
    def db_path(self) -> Path:
        return self.data_dir / "jobs.db"

    @property
    def artifacts_dir(self) -> Path:
        return self.data_dir / "artifacts"

    @property
    def managed_douyin_cookies_file(self) -> Path:
        return self.data_dir / "auth" / "douyin-cookies.txt"

    @classmethod
    def from_env(cls) -> "Settings":
        data_dir = Path(
            os.getenv("APP_DATA_DIR", str(default_data_dir()))
        ).resolve()
        return cls(
            data_dir=data_dir,
            host=os.getenv("APP_HOST", "127.0.0.1"),
            port=int(os.getenv("APP_PORT", "8001")),
            max_workers=int(os.getenv("APP_MAX_WORKERS", "2")),
            job_ttl_hours=int(os.getenv("APP_JOB_TTL_HOURS", "168")),
            max_upload_bytes=int(
                os.getenv("APP_MAX_UPLOAD_BYTES", str(500 * 1024 * 1024))
            ),
            ffmpeg_path=os.getenv("APP_FFMPEG_PATH") or None,
            cookies_file=(
                Path(os.environ["APP_COOKIES_FILE"]).resolve()
                if os.getenv("APP_COOKIES_FILE")
                else None
            ),
            whisper_model_dir=Path(
                os.getenv(
                    "APP_WHISPER_MODEL_DIR",
                    str(data_dir / "models"),
                )
            ).resolve(),
            whisper_model_name=os.getenv(
                "APP_WHISPER_MODEL_NAME", "large-v3-turbo"
            ),
        )


def packaged_ffmpeg() -> Path | None:
    bundle_dir = getattr(sys, "_MEIPASS", None)
    if not bundle_dir:
        return None
    name = "ffmpeg.exe" if sys.platform == "win32" else "ffmpeg"
    candidate = Path(bundle_dir) / "ffmpeg" / name
    return candidate if candidate.is_file() else None


def imageio_ffmpeg_executable() -> Path | None:
    try:
        from imageio_ffmpeg import get_ffmpeg_exe

        candidate = Path(get_ffmpeg_exe())
        return candidate if candidate.is_file() else None
    except (ImportError, OSError, RuntimeError):
        return None


def find_ffmpeg(configured: str | None) -> str | None:
    if configured:
        path = Path(configured)
        if path.is_file():
            return str(path)
        directory_candidate = path / "ffmpeg.exe"
        if directory_candidate.is_file():
            return str(directory_candidate)
        return None
    bundled = packaged_ffmpeg()
    if bundled is not None:
        return str(bundled)
    imageio_binary = imageio_ffmpeg_executable()
    if imageio_binary is not None:
        return str(imageio_binary)
    return shutil.which("ffmpeg")
