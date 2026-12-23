from collections.abc import Callable
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sqlite3

from app.domain import JobStatus, MediaMetadata, Platform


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
    dimensions: dict[str, int]
    group_id: str | None
    entry_index: int | None
    media_id: str | None
    has_audio: bool | None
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
    title_source: str | None = None


class JobStore:
    _UPDATABLE_FIELDS = {
        "status",
        "title",
        "title_source",
        "author",
        "duration",
        "description",
        "tags",
        "qualities",
        "dimensions",
        "has_audio",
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
            connection.execute("BEGIN IMMEDIATE")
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
                ("title_source", "TEXT"),
                ("dimensions", "TEXT NOT NULL DEFAULT '{}'"),
                ("group_id", "TEXT"),
                ("entry_index", "INTEGER"),
                ("media_id", "TEXT"),
                ("has_audio", "INTEGER"),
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
        if "dimensions" in fields:
            fields["dimensions"] = json.dumps(fields["dimensions"])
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

    def finish_probe(
        self, job_id: str, variants: list[tuple[str, MediaMetadata, str | None]]
    ) -> None:
        """Publish the clips together. Each clip owns its files and action state."""
        now = datetime.now(timezone.utc).isoformat()
        group_id = job_id if len(variants) > 1 else None
        with self._connect() as connection:
            for clip_id, media, cover in variants:
                if clip_id != job_id:
                    connection.execute(
                        """
                        INSERT INTO jobs (id, source_url, platform, status, created_at, updated_at)
                        SELECT ?, source_url, platform, status, created_at, ? FROM jobs WHERE id = ?
                        """,
                        (clip_id, now, job_id),
                    )
                connection.execute(
                    """
                    UPDATE jobs SET status = ?, title = ?, title_source = ?, author = ?, duration = ?,
                        description = ?, tags = ?, qualities = ?, dimensions = ?,
                        group_id = ?, entry_index = ?, media_id = ?, cover_filename = ?, has_audio = ?,
                        error_code = NULL, error_message = NULL, updated_at = ? WHERE id = ?
                    """,
                    (
                        JobStatus.READY, media.title, media.title_source, media.author, media.duration,
                        media.description, json.dumps(media.tags, ensure_ascii=False),
                        json.dumps(media.qualities), json.dumps(media.dimensions),
                        group_id, media.entry_index, media.media_id,
                        cover, media.has_audio, now, clip_id,
                    ),
                )

    def clips(self, group_id: str) -> list[JobRecord]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT * FROM jobs WHERE group_id = ? ORDER BY entry_index", (group_id,)
            ).fetchall()
        return [self._record_from_row(row) for row in rows]

    @contextmanager
    def session(self):
        """Only recover jobs when no other process is using this task directory."""
        self.initialize()
        # A shared read lock on a separate SQLite file leaves jobs.db writable.
        # The OS releases it on exit, including a client killing its stdio server.
        with closing(sqlite3.connect(self.db_path.with_suffix(".lock"), timeout=0)) as lock:
            try:
                lock.execute("BEGIN EXCLUSIVE")
            except sqlite3.OperationalError as exc:
                if exc.sqlite_errorcode != sqlite3.SQLITE_BUSY:
                    raise
            else:
                self.recover_interrupted()
                lock.commit()
            lock.execute("PRAGMA busy_timeout=10000")
            lock.execute("BEGIN")
            lock.execute("SELECT count(*) FROM sqlite_schema").fetchone()
            yield

    def recover_interrupted(self) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                UPDATE jobs SET status = CASE
                    WHEN video_filename IS NOT NULL THEN 'completed'
                    WHEN status IN ('queued', 'parsing') THEN 'failed'
                    ELSE 'ready' END,
                    error_code = 'INTERRUPTED',
                    error_message = '上次处理已中断，请重试或重新导入视频',
                    updated_at = ?
                WHERE status NOT IN ('completed', 'ready', 'failed')
                """,
                (datetime.now(timezone.utc).isoformat(),),
            )

    def claim_retry(self, job_id: str) -> bool:
        with self._connect() as connection:
            cursor = connection.execute(
                """
                UPDATE jobs SET status = 'queued', error_code = NULL, error_message = NULL,
                    updated_at = ? WHERE id = ? AND status = 'failed' AND platform != 'upload'
                """,
                (datetime.now(timezone.utc).isoformat(), job_id),
            )
        return cursor.rowcount == 1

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
            title_source=row["title_source"],
            author=row["author"],
            duration=row["duration"],
            description=row["description"],
            tags=json.loads(row["tags"]),
            qualities=json.loads(row["qualities"]),
            selected_quality=row["selected_quality"],
            dimensions=json.loads(row["dimensions"]),
            group_id=row["group_id"],
            entry_index=row["entry_index"],
            media_id=row["media_id"],
            has_audio=bool(row["has_audio"]) if row["has_audio"] is not None else None,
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

    def delete(
        self, job_id: str, *, idle_only: bool = False,
        cleanup: Callable[[str], bool] | None = None,
    ) -> bool:
        sql = "DELETE FROM jobs WHERE id = ?"
        if idle_only:
            sql += " AND status IN ('ready', 'completed', 'failed')"
        with self._connect() as connection:
            cursor = connection.execute(sql, (job_id,))
            if cursor.rowcount and cleanup:
                cleanup(job_id)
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
                UPDATE jobs SET status = ?, updated_at = ?, error_code = NULL, error_message = NULL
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
