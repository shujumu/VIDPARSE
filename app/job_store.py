from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sqlite3

from app.domain import JobStatus, Platform


@dataclass(frozen=True)
class JobRecord:
    id: str
    source_url: str
    platform: Platform
    status: JobStatus
    title: str | None
    author: str | None
    duration: float | None
    description: str | None
    tags: list[str]
    qualities: list[int]
    selected_quality: str | None
    video_filename: str | None
    audio_filename: str | None
    transcript: str | None
    transcript_filename: str | None
    transcript_segments: list[dict[str, object]]
    srt_filename: str | None
    audio_error: str | None
    transcription_error: str | None
    cover_filename: str | None
    error_code: str | None
    error_message: str | None
    created_at: str
    updated_at: str


class JobStore:
    _UPDATABLE_FIELDS = {
        "status",
        "title",
        "author",
        "duration",
        "description",
        "tags",
        "qualities",
        "selected_quality",
        "video_filename",
        "audio_filename",
        "transcript",
        "transcript_filename",
        "transcript_segments",
        "srt_filename",
        "audio_error",
        "transcription_error",
        "cover_filename",
        "error_code",
        "error_message",
    }

    def __init__(self, db_path: Path):
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.db_path, timeout=10)
        connection.row_factory = sqlite3.Row
        return connection

    def initialize(self) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS jobs (
                    id TEXT PRIMARY KEY,
                    source_url TEXT NOT NULL,
                    platform TEXT NOT NULL,
                    status TEXT NOT NULL,
                    title TEXT,
                    author TEXT,
                    duration REAL,
                    description TEXT,
                    tags TEXT NOT NULL DEFAULT '[]',
                    qualities TEXT NOT NULL DEFAULT '[]',
                    selected_quality TEXT,
                    video_filename TEXT,
                    audio_filename TEXT,
                    transcript TEXT,
                    transcript_filename TEXT,
                    transcript_segments TEXT NOT NULL DEFAULT '[]',
                    srt_filename TEXT,
                    audio_error TEXT,
                    transcription_error TEXT,
                    cover_filename TEXT,
                    error_code TEXT,
                    error_message TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            columns = {
                row["name"]
                for row in connection.execute("PRAGMA table_info(jobs)")
            }
            if "selected_quality" not in columns:
                connection.execute(
                    "ALTER TABLE jobs ADD COLUMN selected_quality TEXT"
                )
            if "audio_filename" not in columns:
                connection.execute(
                    "ALTER TABLE jobs ADD COLUMN audio_filename TEXT"
                )
            for name, definition in (
                ("description", "TEXT"),
                ("tags", "TEXT NOT NULL DEFAULT '[]'"),
                ("transcript", "TEXT"),
                ("transcript_filename", "TEXT"),
                ("transcript_segments", "TEXT NOT NULL DEFAULT '[]'"),
                ("srt_filename", "TEXT"),
                ("audio_error", "TEXT"),
                ("transcription_error", "TEXT"),
            ):
                if name not in columns:
                    connection.execute(
                        f"ALTER TABLE jobs ADD COLUMN {name} {definition}"
                    )

    def create(self, job_id: str, source_url: str, platform: Platform) -> JobRecord:
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO jobs (
                    id, source_url, platform, status, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    job_id,
                    source_url,
                    platform.value,
                    JobStatus.QUEUED.value,
                    now,
                    now,
                ),
            )
        job = self.get(job_id)
        assert job is not None
        return job

    def update(self, job_id: str, **fields: object) -> None:
        unknown = set(fields) - self._UPDATABLE_FIELDS
        if unknown:
            raise ValueError(f"不支持的字段: {sorted(unknown)}")
        if not fields:
            return
        if isinstance(fields.get("status"), JobStatus):
            fields["status"] = fields["status"].value
        if "qualities" in fields:
            fields["qualities"] = json.dumps(fields["qualities"])
        if "tags" in fields:
            fields["tags"] = json.dumps(fields["tags"], ensure_ascii=False)
        if "transcript_segments" in fields:
            fields["transcript_segments"] = json.dumps(
                fields["transcript_segments"], ensure_ascii=False
            )
        fields["updated_at"] = datetime.now(timezone.utc).isoformat()
        assignments = ", ".join(f"{name} = ?" for name in fields)
        values = [*fields.values(), job_id]
        with self._connect() as connection:
            connection.execute(
                f"UPDATE jobs SET {assignments} WHERE id = ?",
                values,
            )

    def claim_download(self, job_id: str, quality: str) -> bool:
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as connection:
            cursor = connection.execute(
                """
                UPDATE jobs
                SET status = ?, selected_quality = ?, error_code = NULL,
                    error_message = NULL, updated_at = ?
                WHERE id = ? AND status = ?
                """,
                (
                    JobStatus.DOWNLOADING.value,
                    quality,
                    now,
                    job_id,
                    JobStatus.READY.value,
                ),
            )
        return cursor.rowcount == 1

    def get(self, job_id: str) -> JobRecord | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM jobs WHERE id = ?", (job_id,)
            ).fetchone()
        if row is None:
            return None
        return self._record_from_row(row)

    @staticmethod
    def _record_from_row(row: sqlite3.Row) -> JobRecord:
        return JobRecord(
            id=row["id"],
            source_url=row["source_url"],
            platform=Platform(row["platform"]),
            status=JobStatus(row["status"]),
            title=row["title"],
            author=row["author"],
            duration=row["duration"],
            description=row["description"],
            tags=json.loads(row["tags"]),
            qualities=json.loads(row["qualities"]),
            selected_quality=row["selected_quality"],
            video_filename=row["video_filename"],
            audio_filename=row["audio_filename"],
            transcript=row["transcript"],
            transcript_filename=row["transcript_filename"],
            transcript_segments=json.loads(row["transcript_segments"]),
            srt_filename=row["srt_filename"],
            audio_error=row["audio_error"],
            transcription_error=row["transcription_error"],
            cover_filename=row["cover_filename"],
            error_code=row["error_code"],
            error_message=row["error_message"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    def list_recent(self, limit: int = 20) -> list[JobRecord]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT * FROM jobs ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [self._record_from_row(row) for row in rows]

    def list_expired(self, ttl_hours: int) -> list[str]:
        cutoff = (
            datetime.now(timezone.utc) - timedelta(hours=ttl_hours)
        ).isoformat()
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT id FROM jobs WHERE created_at < ? ORDER BY id",
                (cutoff,),
            ).fetchall()
        return [row["id"] for row in rows]

    def delete(self, job_id: str) -> bool:
        with self._connect() as connection:
            cursor = connection.execute(
                "DELETE FROM jobs WHERE id = ?", (job_id,)
            )
        return cursor.rowcount == 1

    def claim_action(self, job_id: str, target_status: JobStatus) -> bool:
        if target_status not in {
            JobStatus.PROCESSING_AUDIO,
            JobStatus.TRANSCRIBING,
        }:
            raise ValueError("不支持的操作状态")
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as connection:
            cursor = connection.execute(
                """
                UPDATE jobs SET status = ?, updated_at = ?
                WHERE id = ? AND status IN (?, ?)
                """,
                (
                    target_status.value,
                    now,
                    job_id,
                    JobStatus.READY.value,
                    JobStatus.COMPLETED.value,
                ),
            )
        return cursor.rowcount == 1

    def delete_many(self, job_ids: list[str]) -> int:
        if not job_ids:
            return 0
        placeholders = ", ".join("?" for _ in job_ids)
        with self._connect() as connection:
            cursor = connection.execute(
                f"DELETE FROM jobs WHERE id IN ({placeholders})", job_ids
            )
        return cursor.rowcount
