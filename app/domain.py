from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path


class Platform(StrEnum):
    DOUYIN = "douyin"
    BILIBILI = "bilibili"
    UPLOAD = "upload"


class JobStatus(StrEnum):
    QUEUED = "queued"
    PARSING = "parsing"
    READY = "ready"
    DOWNLOADING = "downloading"
    PROCESSING_AUDIO = "processing_audio"
    TRANSCRIBING = "transcribing"
    MERGING = "merging"
    COMPLETED = "completed"
    FAILED = "failed"


@dataclass(frozen=True)
class ParsedInput:
    url: str
    platform: Platform


@dataclass(frozen=True)
class MediaMetadata:
    title: str
    author: str | None
    duration: float | None
    thumbnail_url: str | None
    qualities: list[int] = field(default_factory=list)
    description: str | None = None
    tags: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class ExtractionResult:
    metadata: MediaMetadata
    video_path: Path
    cover_path: Path | None

