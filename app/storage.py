from datetime import datetime, timezone
from pathlib import Path
import shutil


class Storage:
    def __init__(self, artifacts_dir: Path):
        self.artifacts_dir = artifacts_dir.resolve()
        self.artifacts_dir.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def _validate_job_id(job_id: str) -> None:
        allowed = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_"
        if not job_id or any(char not in allowed for char in job_id):
            raise ValueError("非法任务 ID")

    def _job_dir(self, job_id: str) -> Path:
        self._validate_job_id(job_id)
        path = self.artifacts_dir / job_id
        if path.resolve() != path:
            raise ValueError("非法任务目录")
        return path

    def create_job_dir(self, job_id: str) -> Path:
        path = self._job_dir(job_id)
        path.mkdir(parents=True, exist_ok=True)
        return path

    def resolve_artifact(self, job_id: str, filename: str) -> Path:
        job_dir = self._job_dir(job_id)
        candidate = (job_dir / filename).resolve()
        if candidate.parent != job_dir:
            raise ValueError("非法文件路径")
        return candidate

    def delete_job(self, job_id: str) -> bool:
        job_dir = self._job_dir(job_id)
        if not job_dir.is_dir():
            return False
        shutil.rmtree(job_dir)
        return True

    def cleanup_expired(self, ttl_hours: int) -> list[str]:
        cutoff = datetime.now(timezone.utc).timestamp() - ttl_hours * 3600
        removed: list[str] = []
        for child in self.artifacts_dir.iterdir():
            if child.is_dir() and child.stat().st_mtime < cutoff:
                shutil.rmtree(child)
                removed.append(child.name)
        return sorted(removed)
