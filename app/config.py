from dataclasses import dataclass
import os
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    data_dir: Path = Path("data")
    max_workers: int = 2
    job_ttl_hours: int = 24
    max_upload_bytes: int = 500 * 1024 * 1024
    ffmpeg_path: str | None = None

    @property
    def db_path(self) -> Path:
        return self.data_dir / "jobs.db"

    @property
    def artifacts_dir(self) -> Path:
        return self.data_dir / "artifacts"

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            data_dir=Path(os.getenv("APP_DATA_DIR", "data")).resolve(),
            max_workers=int(os.getenv("APP_MAX_WORKERS", "2")),
            job_ttl_hours=int(os.getenv("APP_JOB_TTL_HOURS", "24")),
            max_upload_bytes=int(
                os.getenv("APP_MAX_UPLOAD_BYTES", str(500 * 1024 * 1024))
            ),
            ffmpeg_path=os.getenv("APP_FFMPEG_PATH") or None,
        )
