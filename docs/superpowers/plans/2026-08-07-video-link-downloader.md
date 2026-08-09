# 视频链接解析下载工具 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 创建一个支持抖音、B 站公开链接和分享文案解析，可预览并下载原始可用视频及封面的 FastAPI 网页工具。

**Architecture:** FastAPI 提供任务创建、状态查询和安全文件下载接口，SQLite 持久化任务状态，线程池执行 yt-dlp 下载和 FFmpeg 合并。平台输入识别、文件存储、任务存储和提取器各自独立，前端使用无构建步骤的 HTML/CSS/JavaScript 工作台轮询任务进度。

**Tech Stack:** Python 3.11+、FastAPI、SQLite、yt-dlp、FFmpeg、Jinja2、pytest、HTTPX、Playwright

---

## 文件结构

```text
app/
  __init__.py               # Python 包入口
  config.py                 # 环境配置和依赖探测
  domain.py                 # 平台、任务状态和领域数据结构
  url_parser.py             # 分享文案 URL 提取及平台识别
  storage.py                # 任务目录、文件路径和过期清理
  job_store.py              # SQLite 任务持久化
  extractor.py              # yt-dlp 元数据解析、下载和错误映射
  task_runner.py            # 后台任务状态推进
  main.py                   # FastAPI 应用、路由和生命周期
  templates/index.html      # 单页工作台
  static/app.js             # 表单提交、轮询和安全 DOM 更新
  static/styles.css         # 响应式界面样式
tests/
  conftest.py
  test_config.py
  test_url_parser.py
  test_storage.py
  test_job_store.py
  test_extractor.py
  test_task_runner.py
  test_api.py
  test_live_extraction.py
.gitignore
pyproject.toml
README.md
run.ps1
```

### Task 1: 建立项目骨架和配置

**Files:**
- Create: `.gitignore`
- Create: `pyproject.toml`
- Create: `app/__init__.py`
- Create: `app/config.py`
- Create: `tests/test_config.py`

- [ ] **Step 1: 初始化 Git 仓库并写忽略规则**

Run:

```powershell
git init
```

Create `.gitignore`:

```gitignore
.venv/
__pycache__/
.pytest_cache/
*.py[cod]
data/
artifacts/
*.db
playwright-report/
test-results/
```

- [ ] **Step 2: 写项目依赖声明**

Create `pyproject.toml`:

```toml
[build-system]
requires = ["setuptools>=75"]
build-backend = "setuptools.build_meta"

[project]
name = "video-link-downloader"
version = "0.1.0"
requires-python = ">=3.11"
dependencies = [
  "fastapi>=0.115,<1",
  "uvicorn[standard]>=0.30,<1",
  "jinja2>=3.1,<4",
  "python-multipart>=0.0.20,<1",
  "yt-dlp>=2025.1.15",
]

[project.optional-dependencies]
dev = [
  "httpx>=0.28,<1",
  "pytest>=8.3,<9",
  "pytest-asyncio>=0.25,<1",
]

[tool.pytest.ini_options]
testpaths = ["tests"]
addopts = "-q"
markers = ["live: requires public network resources"]
```

Install the project before the first test run:

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -e ".[dev]"
```

- [ ] **Step 3: 写失败的配置测试**

Create `tests/test_config.py`:

```python
from pathlib import Path

from app.config import Settings


def test_settings_resolve_paths_under_data_dir(tmp_path: Path):
    settings = Settings(data_dir=tmp_path)

    assert settings.db_path == tmp_path / "jobs.db"
    assert settings.artifacts_dir == tmp_path / "artifacts"
    assert settings.max_workers == 2
    assert settings.job_ttl_hours == 24
```

- [ ] **Step 4: 运行测试确认失败**

Run:

```powershell
python -m pytest tests/test_config.py -q
```

Expected: FAIL with `ModuleNotFoundError: No module named 'app.config'`.

- [ ] **Step 5: 实现最小配置对象**

Create `app/__init__.py` as an empty file.

Create `app/config.py`:

```python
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
            max_upload_bytes=int(os.getenv("APP_MAX_UPLOAD_BYTES", str(500 * 1024 * 1024))),
            ffmpeg_path=os.getenv("APP_FFMPEG_PATH") or None,
        )
```

- [ ] **Step 6: 运行测试确认通过**

Run: `python -m pytest tests/test_config.py -q`

Expected: `1 passed`.

- [ ] **Step 7: 提交项目骨架**

```powershell
git add .gitignore pyproject.toml app/__init__.py app/config.py tests/test_config.py
git commit -m "chore: bootstrap video downloader project"
```

### Task 2: 实现分享文案 URL 提取和平台识别

**Files:**
- Create: `app/domain.py`
- Create: `app/url_parser.py`
- Create: `tests/test_url_parser.py`

- [ ] **Step 1: 写 URL 解析失败测试**

Create `tests/test_url_parser.py`:

```python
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
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/test_url_parser.py -q`

Expected: FAIL because `app.domain` and `app.url_parser` do not exist.

- [ ] **Step 3: 定义平台和解析结果**

Create `app/domain.py`:

```python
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
    DOWNLOADING = "downloading"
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


@dataclass(frozen=True)
class ExtractionResult:
    metadata: MediaMetadata
    video_path: Path
    cover_path: Path | None
```

- [ ] **Step 4: 实现严格的平台白名单解析**

Create `app/url_parser.py`:

```python
import re
from urllib.parse import urlsplit

from app.domain import ParsedInput, Platform


URL_PATTERN = re.compile(r"https?://[^\s<>\"']+", re.IGNORECASE)


class InputError(ValueError):
    pass


def _is_host(host: str, allowed: tuple[str, ...]) -> bool:
    normalized = host.lower().rstrip(".")
    return any(normalized == item or normalized.endswith(f".{item}") for item in allowed)


def parse_input(text: str) -> ParsedInput:
    match = URL_PATTERN.search(text.strip())
    if not match:
        raise InputError("未找到有效的 http 或 https 链接")

    url = match.group(0).rstrip("。；，,;！!）)")
    parts = urlsplit(url)
    host = parts.hostname or ""

    if _is_host(host, ("douyin.com", "iesdouyin.com")):
        platform = Platform.DOUYIN
    elif _is_host(host, ("bilibili.com", "b23.tv")):
        platform = Platform.BILIBILI
    else:
        raise InputError("当前仅支持抖音和 B 站公开链接")

    return ParsedInput(url=url, platform=platform)
```

- [ ] **Step 5: 运行测试确认通过**

Run: `python -m pytest tests/test_url_parser.py -q`

Expected: `7 passed`.

- [ ] **Step 6: 提交 URL 解析器**

```powershell
git add app/domain.py app/url_parser.py tests/test_url_parser.py
git commit -m "feat: parse douyin and bilibili share links"
```

### Task 3: 实现隔离文件存储和过期清理

**Files:**
- Create: `app/storage.py`
- Create: `tests/test_storage.py`

- [ ] **Step 1: 写文件隔离和清理失败测试**

Create `tests/test_storage.py`:

```python
from datetime import datetime, timedelta, timezone
from pathlib import Path
import os

import pytest

from app.storage import Storage


def test_job_directory_is_scoped_under_artifacts(tmp_path: Path):
    storage = Storage(tmp_path)

    job_dir = storage.create_job_dir("abc-123")

    assert job_dir == tmp_path / "abc-123"
    assert job_dir.is_dir()


def test_resolve_artifact_rejects_path_traversal(tmp_path: Path):
    storage = Storage(tmp_path)
    storage.create_job_dir("abc-123")

    with pytest.raises(ValueError):
        storage.resolve_artifact("abc-123", "../secret.txt")


def test_cleanup_removes_only_expired_job_directories(tmp_path: Path):
    storage = Storage(tmp_path)
    old_dir = storage.create_job_dir("old")
    fresh_dir = storage.create_job_dir("fresh")
    old_time = (datetime.now(timezone.utc) - timedelta(hours=25)).timestamp()
    os.utime(old_dir, (old_time, old_time))

    removed = storage.cleanup_expired(ttl_hours=24)

    assert removed == ["old"]
    assert not old_dir.exists()
    assert fresh_dir.exists()
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/test_storage.py -q`

Expected: FAIL because `app.storage` does not exist.

- [ ] **Step 3: 实现存储服务**

Create `app/storage.py`:

```python
from datetime import datetime, timezone
from pathlib import Path
import shutil


class Storage:
    def __init__(self, artifacts_dir: Path):
        self.artifacts_dir = artifacts_dir.resolve()
        self.artifacts_dir.mkdir(parents=True, exist_ok=True)

    def create_job_dir(self, job_id: str) -> Path:
        if not job_id or any(char not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_" for char in job_id):
            raise ValueError("非法任务 ID")
        path = self.artifacts_dir / job_id
        path.mkdir(parents=True, exist_ok=True)
        return path

    def resolve_artifact(self, job_id: str, filename: str) -> Path:
        job_dir = self.create_job_dir(job_id).resolve()
        candidate = (job_dir / filename).resolve()
        if candidate.parent != job_dir:
            raise ValueError("非法文件路径")
        return candidate

    def cleanup_expired(self, ttl_hours: int) -> list[str]:
        cutoff = datetime.now(timezone.utc).timestamp() - ttl_hours * 3600
        removed: list[str] = []
        for child in self.artifacts_dir.iterdir():
            if child.is_dir() and child.stat().st_mtime < cutoff:
                shutil.rmtree(child)
                removed.append(child.name)
        return sorted(removed)
```

- [ ] **Step 4: 运行测试确认通过**

Run: `python -m pytest tests/test_storage.py -q`

Expected: `3 passed`.

- [ ] **Step 5: 提交存储服务**

```powershell
git add app/storage.py tests/test_storage.py
git commit -m "feat: isolate and clean task artifacts"
```

### Task 4: 实现 SQLite 任务存储

**Files:**
- Create: `app/job_store.py`
- Create: `tests/test_job_store.py`

- [ ] **Step 1: 写任务持久化失败测试**

Create `tests/test_job_store.py`:

```python
from pathlib import Path

from app.domain import JobStatus, Platform
from app.job_store import JobStore


def test_create_update_and_reload_job(tmp_path: Path):
    store = JobStore(tmp_path / "jobs.db")
    store.initialize()

    store.create("job-1", "https://b23.tv/abc", Platform.BILIBILI)
    store.update(
        "job-1",
        status=JobStatus.COMPLETED,
        title="测试视频",
        video_filename="video.mp4",
        qualities=[1080, 720],
    )
    job = store.get("job-1")

    assert job is not None
    assert job.status is JobStatus.COMPLETED
    assert job.platform is Platform.BILIBILI
    assert job.title == "测试视频"
    assert job.qualities == [1080, 720]
    assert job.video_filename == "video.mp4"
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/test_job_store.py -q`

Expected: FAIL because `app.job_store` does not exist.

- [ ] **Step 3: 实现任务数据模型和 SQLite 操作**

Create `app/job_store.py`:

```python
from dataclasses import dataclass
from datetime import datetime, timezone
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
    qualities: list[int]
    video_filename: str | None
    cover_filename: str | None
    error_code: str | None
    error_message: str | None
    created_at: str
    updated_at: str


class JobStore:
    def __init__(self, db_path: Path):
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.db_path)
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
                    qualities TEXT NOT NULL DEFAULT '[]',
                    video_filename TEXT,
                    cover_filename TEXT,
                    error_code TEXT,
                    error_message TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )

    def create(self, job_id: str, source_url: str, platform: Platform) -> JobRecord:
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as connection:
            connection.execute(
                "INSERT INTO jobs (id, source_url, platform, status, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
                (job_id, source_url, platform.value, JobStatus.QUEUED.value, now, now),
            )
        job = self.get(job_id)
        assert job is not None
        return job

    def update(self, job_id: str, **fields: object) -> None:
        allowed = {
            "status", "title", "author", "duration", "qualities",
            "video_filename", "cover_filename", "error_code", "error_message",
        }
        unknown = set(fields) - allowed
        if unknown:
            raise ValueError(f"不支持的字段: {sorted(unknown)}")
        if "status" in fields and isinstance(fields["status"], JobStatus):
            fields["status"] = fields["status"].value
        if "qualities" in fields:
            fields["qualities"] = json.dumps(fields["qualities"])
        fields["updated_at"] = datetime.now(timezone.utc).isoformat()
        assignments = ", ".join(f"{name} = ?" for name in fields)
        values = [*fields.values(), job_id]
        with self._connect() as connection:
            connection.execute(f"UPDATE jobs SET {assignments} WHERE id = ?", values)

    def get(self, job_id: str) -> JobRecord | None:
        with self._connect() as connection:
            row = connection.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        if row is None:
            return None
        return JobRecord(
            id=row["id"], source_url=row["source_url"], platform=Platform(row["platform"]),
            status=JobStatus(row["status"]), title=row["title"], author=row["author"],
            duration=row["duration"], qualities=json.loads(row["qualities"]),
            video_filename=row["video_filename"], cover_filename=row["cover_filename"],
            error_code=row["error_code"], error_message=row["error_message"],
            created_at=row["created_at"], updated_at=row["updated_at"],
        )
```

- [ ] **Step 4: 运行测试确认通过**

Run: `python -m pytest tests/test_job_store.py -q`

Expected: `1 passed`.

- [ ] **Step 5: 提交任务存储**

```powershell
git add app/job_store.py tests/test_job_store.py
git commit -m "feat: persist download job state"
```

### Task 5: 实现 yt-dlp 提取器和错误映射

**Files:**
- Create: `app/extractor.py`
- Create: `tests/test_extractor.py`

- [ ] **Step 1: 写格式选择、元数据映射和下载失败测试**

Create `tests/test_extractor.py`:

```python
from pathlib import Path

import pytest

from app.domain import ParsedInput, Platform
from app.extractor import ExtractorError, YtDlpExtractor, format_selector


class FakeYdl:
    def __init__(self, options, info):
        self.options = options
        self.info = info

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def extract_info(self, _url, download):
        if download:
            output = Path(self.options["paths"]["home"]) / "video.mp4"
            output.write_bytes(b"video")
        return self.info


def test_format_selector_uses_best_muxable_fallback():
    assert format_selector("best") == "bv*+ba/b"
    assert format_selector("720") == "bv*[height<=720]+ba/b[height<=720]"


def test_probe_maps_metadata_and_unique_qualities(tmp_path: Path):
    info = {
        "title": "示例",
        "uploader": "作者",
        "duration": 12.5,
        "thumbnail": "https://i.example/cover.jpg",
        "formats": [
            {"vcodec": "avc1", "height": 720},
            {"vcodec": "avc1", "height": 1080},
            {"vcodec": "avc1", "height": 720},
            {"vcodec": "none", "height": None},
        ],
    }
    extractor = YtDlpExtractor(ydl_factory=lambda options: FakeYdl(options, info))

    metadata = extractor.probe(ParsedInput("https://b23.tv/abc", Platform.BILIBILI))

    assert metadata.title == "示例"
    assert metadata.qualities == [1080, 720]


def test_download_writes_video_with_task_scoped_name(tmp_path: Path):
    info = {"title": "示例", "formats": []}
    extractor = YtDlpExtractor(ydl_factory=lambda options: FakeYdl(options, info))

    path = extractor.download("https://b23.tv/abc", tmp_path)

    assert path == tmp_path / "video.mp4"


@pytest.mark.parametrize(
    ("message", "code"),
    [
        ("Sign in to confirm your age", "LOGIN_REQUIRED"),
        ("ffmpeg not found", "FFMPEG_MISSING"),
        ("Unsupported URL", "UNSUPPORTED_URL"),
    ],
)
def test_error_mapping(message, code):
    error = ExtractorError.from_message(message)
    assert error.code == code
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/test_extractor.py -q`

Expected: FAIL because `app.extractor` does not exist.

- [ ] **Step 3: 实现提取器**

Create `app/extractor.py`:

```python
from collections.abc import Callable
from pathlib import Path
from typing import Any

from yt_dlp import YoutubeDL
from yt_dlp.utils import DownloadError

from app.domain import MediaMetadata, ParsedInput


def format_selector(quality: str) -> str:
    if quality == "best":
        return "bv*+ba/b"
    height = int(quality)
    return f"bv*[height<={height}]+ba/b[height<={height}]"


class ExtractorError(RuntimeError):
    def __init__(self, code: str, user_message: str):
        super().__init__(user_message)
        self.code = code
        self.user_message = user_message

    @classmethod
    def from_message(cls, message: str) -> "ExtractorError":
        lowered = message.lower()
        if "sign in" in lowered or "cookies" in lowered or "login" in lowered:
            return cls("LOGIN_REQUIRED", "该资源需要登录或当前不可公开访问")
        if "ffmpeg" in lowered and ("not found" in lowered or "not installed" in lowered):
            return cls("FFMPEG_MISSING", "未找到 FFmpeg，无法完成音视频合并")
        if "unsupported url" in lowered:
            return cls("UNSUPPORTED_URL", "当前解析器不支持该链接")
        if "unavailable" in lowered or "private" in lowered:
            return cls("RESOURCE_UNAVAILABLE", "视频已失效、私密或不可访问")
        return cls("EXTRACTION_FAILED", "视频解析失败，平台规则可能已变化")


class YtDlpExtractor:
    def __init__(
        self,
        ffmpeg_path: str | None = None,
        ydl_factory: Callable[[dict[str, Any]], Any] = YoutubeDL,
    ):
        self.ffmpeg_path = ffmpeg_path
        self.ydl_factory = ydl_factory

    def _base_options(self) -> dict[str, Any]:
        options: dict[str, Any] = {
            "quiet": True,
            "no_warnings": True,
            "noplaylist": True,
            "socket_timeout": 20,
        }
        if self.ffmpeg_path:
            options["ffmpeg_location"] = self.ffmpeg_path
        return options

    def probe(self, parsed: ParsedInput) -> MediaMetadata:
        options = {**self._base_options(), "skip_download": True}
        try:
            with self.ydl_factory(options) as ydl:
                info = ydl.extract_info(parsed.url, download=False)
        except DownloadError as exc:
            raise ExtractorError.from_message(str(exc)) from exc
        qualities = sorted(
            {
                int(item["height"])
                for item in info.get("formats", [])
                if item.get("vcodec") not in (None, "none") and item.get("height")
            },
            reverse=True,
        )
        return MediaMetadata(
            title=info.get("title") or "未命名视频",
            author=info.get("uploader") or info.get("creator"),
            duration=info.get("duration"),
            thumbnail_url=info.get("thumbnail"),
            qualities=qualities,
        )

    def download(self, url: str, job_dir: Path, quality: str = "best") -> Path:
        options = {
            **self._base_options(),
            "format": format_selector(quality),
            "merge_output_format": "mp4",
            "paths": {"home": str(job_dir)},
            "outtmpl": {"default": "video.%(ext)s"},
            "writethumbnail": True,
        }
        try:
            with self.ydl_factory(options) as ydl:
                ydl.extract_info(url, download=True)
        except DownloadError as exc:
            raise ExtractorError.from_message(str(exc)) from exc

        candidates = sorted(job_dir.glob("video.*"))
        video = next((path for path in candidates if path.suffix.lower() in {".mp4", ".webm", ".mkv"}), None)
        if video is None:
            raise ExtractorError("OUTPUT_MISSING", "下载完成但未找到可播放文件")
        return video

    @staticmethod
    def find_cover(job_dir: Path) -> Path | None:
        return next(
            (path for path in sorted(job_dir.glob("video.*")) if path.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}),
            None,
        )
```

- [ ] **Step 4: 运行测试确认通过**

Run: `python -m pytest tests/test_extractor.py -q`

Expected: all tests pass without network access.

- [ ] **Step 5: 提交提取器**

```powershell
git add app/extractor.py tests/test_extractor.py
git commit -m "feat: extract and download public media"
```

### Task 6: 实现后台任务状态推进

**Files:**
- Create: `app/task_runner.py`
- Create: `tests/test_task_runner.py`

- [ ] **Step 1: 写成功和失败状态测试**

Create `tests/test_task_runner.py`:

```python
from pathlib import Path

from app.domain import ExtractionResult, JobStatus, MediaMetadata, ParsedInput, Platform
from app.extractor import ExtractorError
from app.job_store import JobStore
from app.storage import Storage
from app.task_runner import TaskRunner


class ImmediateExecutor:
    def submit(self, function, *args):
        function(*args)


class SuccessfulExtractor:
    def probe(self, _parsed):
        return MediaMetadata("标题", "作者", 10, None, [1080, 720])

    def download(self, _url, job_dir, quality="best"):
        path = job_dir / "video.mp4"
        path.write_bytes(b"video")
        return path

    def find_cover(self, _job_dir):
        return None


class FailingExtractor(SuccessfulExtractor):
    def probe(self, _parsed):
        raise ExtractorError("LOGIN_REQUIRED", "该资源需要登录")


def make_runner(tmp_path: Path, extractor):
    store = JobStore(tmp_path / "jobs.db")
    store.initialize()
    storage = Storage(tmp_path / "artifacts")
    runner = TaskRunner(store, storage, extractor, ImmediateExecutor())
    return runner, store


def test_successful_task_reaches_completed(tmp_path: Path):
    runner, store = make_runner(tmp_path, SuccessfulExtractor())
    parsed = ParsedInput("https://b23.tv/abc", Platform.BILIBILI)
    store.create("job-1", parsed.url, parsed.platform)

    runner.submit("job-1", parsed)

    job = store.get("job-1")
    assert job is not None
    assert job.status is JobStatus.COMPLETED
    assert job.video_filename == "video.mp4"
    assert job.qualities == [1080, 720]


def test_failed_task_keeps_user_facing_error(tmp_path: Path):
    runner, store = make_runner(tmp_path, FailingExtractor())
    parsed = ParsedInput("https://b23.tv/abc", Platform.BILIBILI)
    store.create("job-2", parsed.url, parsed.platform)

    runner.submit("job-2", parsed)

    job = store.get("job-2")
    assert job is not None
    assert job.status is JobStatus.FAILED
    assert job.error_code == "LOGIN_REQUIRED"
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/test_task_runner.py -q`

Expected: FAIL because `app.task_runner` does not exist.

- [ ] **Step 3: 实现任务执行器**

Create `app/task_runner.py`:

```python
from concurrent.futures import Executor

from app.domain import JobStatus, ParsedInput
from app.extractor import ExtractorError, YtDlpExtractor
from app.job_store import JobStore
from app.storage import Storage


class TaskRunner:
    def __init__(self, store: JobStore, storage: Storage, extractor: YtDlpExtractor, executor: Executor):
        self.store = store
        self.storage = storage
        self.extractor = extractor
        self.executor = executor

    def submit(self, job_id: str, parsed: ParsedInput) -> None:
        self.executor.submit(self._run, job_id, parsed)

    def _run(self, job_id: str, parsed: ParsedInput) -> None:
        try:
            self.store.update(job_id, status=JobStatus.PARSING)
            metadata = self.extractor.probe(parsed)
            self.store.update(
                job_id,
                title=metadata.title,
                author=metadata.author,
                duration=metadata.duration,
                qualities=metadata.qualities,
                status=JobStatus.DOWNLOADING,
            )
            job_dir = self.storage.create_job_dir(job_id)
            video_path = self.extractor.download(parsed.url, job_dir)
            cover_path = self.extractor.find_cover(job_dir)
            self.store.update(
                job_id,
                status=JobStatus.COMPLETED,
                video_filename=video_path.name,
                cover_filename=cover_path.name if cover_path else None,
            )
        except ExtractorError as exc:
            self.store.update(
                job_id,
                status=JobStatus.FAILED,
                error_code=exc.code,
                error_message=exc.user_message,
            )
        except Exception:
            self.store.update(
                job_id,
                status=JobStatus.FAILED,
                error_code="INTERNAL_ERROR",
                error_message="服务器处理失败，请稍后重试",
            )
```

- [ ] **Step 4: 运行测试确认通过**

Run: `python -m pytest tests/test_task_runner.py -q`

Expected: `2 passed`.

- [ ] **Step 5: 提交后台任务管线**

```powershell
git add app/task_runner.py tests/test_task_runner.py
git commit -m "feat: process downloads in background jobs"
```

### Task 7: 实现 FastAPI 接口和安全文件下载

**Files:**
- Create: `app/main.py`
- Create: `tests/conftest.py`
- Create: `tests/test_api.py`

- [ ] **Step 1: 写 API 失败测试**

Create `tests/test_api.py`:

```python
from pathlib import Path

from fastapi.testclient import TestClient

from app.config import Settings
from app.domain import JobStatus
from app.main import create_app


def test_create_job_and_read_completed_result(tmp_path: Path):
    app = create_app(Settings(data_dir=tmp_path), run_jobs_inline=True)
    app.state.runner.extractor.probe = lambda _parsed: type(
        "Metadata",
        (),
        {"title": "示例", "author": "作者", "duration": 3, "qualities": [720]},
    )()

    def fake_download(_url, job_dir, quality="best"):
        path = job_dir / "video.mp4"
        path.write_bytes(b"video")
        return path

    app.state.runner.extractor.download = fake_download
    app.state.runner.extractor.find_cover = lambda _job_dir: None

    with TestClient(app) as client:
        response = client.post("/api/jobs", json={"input_text": "https://b23.tv/abc"})
        assert response.status_code == 202
        job_id = response.json()["id"]

        result = client.get(f"/api/jobs/{job_id}")
        assert result.status_code == 200
        assert result.json()["status"] == JobStatus.COMPLETED.value
        assert result.json()["video_url"] == f"/api/jobs/{job_id}/video"

        video = client.get(f"/api/jobs/{job_id}/video")
        assert video.status_code == 200
        assert video.content == b"video"


def test_rejects_unsupported_link(tmp_path: Path):
    app = create_app(Settings(data_dir=tmp_path), run_jobs_inline=True)
    with TestClient(app) as client:
        response = client.post("/api/jobs", json={"input_text": "https://example.com/video"})
    assert response.status_code == 422


def test_missing_job_returns_404(tmp_path: Path):
    app = create_app(Settings(data_dir=tmp_path), run_jobs_inline=True)
    with TestClient(app) as client:
        response = client.get("/api/jobs/not-found")
    assert response.status_code == 404


def test_local_video_upload_is_saved_as_completed_job(tmp_path: Path):
    app = create_app(Settings(data_dir=tmp_path), run_jobs_inline=True)
    with TestClient(app) as client:
        response = client.post(
            "/api/uploads",
            files={"file": ("clip.mp4", b"video", "video/mp4")},
        )
        assert response.status_code == 201
        payload = response.json()
        assert payload["status"] == "completed"
        assert payload["platform"] == "upload"
        downloaded = client.get(payload["video_url"])
        assert downloaded.content == b"video"
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/test_api.py -q`

Expected: FAIL because `app.main` does not exist.

- [ ] **Step 3: 实现应用工厂和 API**

Create `app/main.py`:

```python
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import asynccontextmanager
from pathlib import Path
import uuid

from fastapi import FastAPI, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field
from starlette.requests import Request

from app.config import Settings
from app.domain import JobStatus, Platform
from app.extractor import YtDlpExtractor
from app.job_store import JobRecord, JobStore
from app.storage import Storage
from app.task_runner import TaskRunner
from app.url_parser import InputError, parse_input


APP_DIR = Path(__file__).parent


class InlineExecutor:
    def submit(self, function, *args):
        future = Future()
        try:
            future.set_result(function(*args))
        except Exception as exc:
            future.set_exception(exc)
        return future


class CreateJobRequest(BaseModel):
    input_text: str = Field(min_length=1, max_length=4096)


def job_payload(job: JobRecord) -> dict[str, object]:
    return {
        "id": job.id,
        "platform": job.platform.value,
        "status": job.status.value,
        "title": job.title,
        "author": job.author,
        "duration": job.duration,
        "qualities": job.qualities,
        "error_code": job.error_code,
        "error_message": job.error_message,
        "video_url": f"/api/jobs/{job.id}/video" if job.video_filename else None,
        "cover_url": f"/api/jobs/{job.id}/cover" if job.cover_filename else None,
    }


def create_app(settings: Settings | None = None, run_jobs_inline: bool = False) -> FastAPI:
    settings = settings or Settings.from_env()
    store = JobStore(settings.db_path)
    storage = Storage(settings.artifacts_dir)
    extractor = YtDlpExtractor(settings.ffmpeg_path)
    executor = InlineExecutor() if run_jobs_inline else ThreadPoolExecutor(max_workers=settings.max_workers)
    runner = TaskRunner(store, storage, extractor, executor)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        store.initialize()
        storage.cleanup_expired(settings.job_ttl_hours)
        yield
        if isinstance(executor, ThreadPoolExecutor):
            executor.shutdown(wait=True, cancel_futures=False)

    app = FastAPI(title="视频素材解析", lifespan=lifespan)
    app.state.store = store
    app.state.storage = storage
    app.state.runner = runner
    templates = Jinja2Templates(directory=APP_DIR / "templates")
    app.mount("/static", StaticFiles(directory=APP_DIR / "static", check_dir=False), name="static")

    @app.get("/", response_class=HTMLResponse)
    async def index(request: Request):
        return templates.TemplateResponse(request=request, name="index.html")

    @app.post("/api/jobs", status_code=202)
    async def create_job(request: CreateJobRequest):
        try:
            parsed = parse_input(request.input_text)
        except InputError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        job_id = uuid.uuid4().hex
        job = store.create(job_id, parsed.url, parsed.platform)
        runner.submit(job_id, parsed)
        return job_payload(store.get(job_id) or job)

    @app.post("/api/uploads", status_code=201)
    async def upload_video(file: UploadFile):
        original_name = file.filename or "upload.mp4"
        suffix = Path(original_name).suffix.lower()
        if suffix not in {".mp4", ".webm", ".mov", ".mkv"}:
            raise HTTPException(status_code=415, detail="仅支持常见视频文件")
        job_id = uuid.uuid4().hex
        store.create(job_id, f"upload://{original_name}", Platform.UPLOAD)
        job_dir = storage.create_job_dir(job_id)
        destination = job_dir / f"video{suffix}"
        size = 0
        try:
            with destination.open("wb") as output:
                while chunk := await file.read(1024 * 1024):
                    size += len(chunk)
                    if size > settings.max_upload_bytes:
                        raise HTTPException(status_code=413, detail="上传文件超过大小限制")
                    output.write(chunk)
        except Exception:
            destination.unlink(missing_ok=True)
            raise
        store.update(
            job_id,
            status=JobStatus.COMPLETED,
            title=Path(original_name).stem,
            video_filename=destination.name,
        )
        job = store.get(job_id)
        assert job is not None
        return job_payload(job)

    @app.get("/api/jobs/{job_id}")
    async def get_job(job_id: str):
        job = store.get(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="任务不存在")
        return job_payload(job)

    def artifact_response(job_id: str, kind: str) -> FileResponse:
        job = store.get(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="任务不存在")
        filename = job.video_filename if kind == "video" else job.cover_filename
        if not filename:
            raise HTTPException(status_code=404, detail="文件不存在")
        try:
            path = storage.resolve_artifact(job_id, filename)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="非法文件路径") from exc
        if not path.is_file():
            raise HTTPException(status_code=404, detail="文件已过期")
        return FileResponse(path, filename=path.name)

    @app.get("/api/jobs/{job_id}/video")
    async def download_video(job_id: str):
        return artifact_response(job_id, "video")

    @app.get("/api/jobs/{job_id}/cover")
    async def download_cover(job_id: str):
        return artifact_response(job_id, "cover")

    return app


app = create_app()
```

- [ ] **Step 4: 运行 API 测试确认通过**

Run: `python -m pytest tests/test_api.py -q`

Expected: `4 passed`.

- [ ] **Step 5: 提交 API**

```powershell
git add app/main.py tests/test_api.py
git commit -m "feat: expose download job API"
```

### Task 8: 实现实际工具工作台

**Files:**
- Create: `app/templates/index.html`
- Create: `app/static/app.js`
- Create: `app/static/styles.css`
- Modify: `tests/test_api.py`

- [ ] **Step 1: 增加首页结构失败测试**

Append to `tests/test_api.py`:

```python
def test_homepage_contains_tool_controls(tmp_path: Path):
    app = create_app(Settings(data_dir=tmp_path), run_jobs_inline=True)
    with TestClient(app) as client:
        response = client.get("/")

    assert response.status_code == 200
    assert 'id="source-input"' in response.text
    assert 'id="parse-button"' in response.text
    assert 'id="result-panel"' in response.text
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/test_api.py::test_homepage_contains_tool_controls -q`

Expected: FAIL because the template does not exist.

- [ ] **Step 3: 创建无营销页的工具界面**

Create `app/templates/index.html`:

```html
<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>视频素材解析</title>
  <link rel="stylesheet" href="/static/styles.css">
</head>
<body>
  <header class="app-header">
    <div>
      <strong>视频素材解析</strong>
      <span>抖音 · B 站</span>
    </div>
  </header>

  <main>
    <section class="input-band" aria-labelledby="tool-title">
      <div class="content-width">
        <h1 id="tool-title">解析视频链接</h1>
        <label for="source-input">视频链接或分享文案</label>
        <textarea id="source-input" rows="4" placeholder="粘贴抖音或 B 站链接"></textarea>
        <div class="input-actions">
          <span id="platform-hint" aria-live="polite">支持公开可访问的视频</span>
          <button id="parse-button" type="button">开始解析</button>
        </div>
        <div class="upload-row">
          <label for="video-file">或选择本地视频</label>
          <input id="video-file" type="file" accept="video/mp4,video/webm,video/quicktime,video/x-matroska">
          <button id="upload-button" class="secondary-button" type="button">上传视频</button>
        </div>
      </div>
    </section>

    <section id="status-panel" class="status-band" hidden>
      <div class="content-width status-row">
        <progress id="task-progress" max="100" value="10"></progress>
        <span id="status-text" aria-live="polite"></span>
      </div>
    </section>

    <section id="error-panel" class="error-band" hidden>
      <div class="content-width">
        <strong>解析失败</strong>
        <p id="error-text"></p>
      </div>
    </section>

    <section id="result-panel" class="result-band" hidden>
      <div class="content-width result-grid">
        <div class="media-viewer">
          <video id="video-preview" controls preload="metadata"></video>
        </div>
        <div class="media-details">
          <p id="platform-label" class="eyebrow"></p>
          <h2 id="video-title"></h2>
          <dl>
            <div><dt>作者</dt><dd id="video-author">-</dd></div>
            <div><dt>时长</dt><dd id="video-duration">-</dd></div>
            <div><dt>可用清晰度</dt><dd id="video-qualities">-</dd></div>
          </dl>
          <div class="download-actions">
            <a id="video-download" class="primary-action" download>下载视频</a>
            <a id="cover-download" class="secondary-action" download hidden>下载封面</a>
          </div>
        </div>
      </div>
    </section>
  </main>

  <footer>仅处理公开可访问或已获得授权的内容</footer>
  <script src="/static/app.js" defer></script>
</body>
</html>
```

- [ ] **Step 4: 创建稳定、响应式样式**

Create `app/static/styles.css`:

```css
:root {
  color-scheme: light;
  font-family: Inter, "Microsoft YaHei", system-ui, sans-serif;
  color: #17201c;
  background: #f4f6f5;
  letter-spacing: 0;
}
* { box-sizing: border-box; }
body { margin: 0; min-width: 320px; }
button, textarea, a { font: inherit; }
.content-width { width: min(1080px, calc(100% - 32px)); margin: 0 auto; }
.app-header { height: 64px; display: flex; align-items: center; background: #ffffff; border-bottom: 1px solid #dbe2de; }
.app-header > div { width: min(1080px, calc(100% - 32px)); margin: 0 auto; display: flex; align-items: baseline; gap: 12px; }
.app-header strong { font-size: 18px; }
.app-header span { color: #66736d; font-size: 13px; }
.input-band { padding: 44px 0 36px; background: #ffffff; border-bottom: 1px solid #dbe2de; }
h1 { margin: 0 0 24px; font-size: 28px; line-height: 1.25; }
label { display: block; margin-bottom: 8px; font-weight: 650; }
textarea { width: 100%; min-height: 112px; resize: vertical; padding: 14px 16px; border: 1px solid #aeb9b3; border-radius: 6px; background: #ffffff; color: inherit; line-height: 1.6; }
textarea:focus { outline: 3px solid #cdeee1; border-color: #087a57; }
.input-actions { min-height: 48px; margin-top: 14px; display: flex; align-items: center; justify-content: space-between; gap: 16px; }
.input-actions span { color: #66736d; font-size: 13px; }
.upload-row { margin-top: 18px; padding-top: 18px; border-top: 1px solid #dbe2de; display: grid; grid-template-columns: auto minmax(0, 1fr) auto; gap: 12px; align-items: center; }
.upload-row label { margin: 0; }
button, .primary-action, .secondary-action { min-height: 44px; display: inline-flex; align-items: center; justify-content: center; border-radius: 6px; padding: 0 18px; text-decoration: none; cursor: pointer; }
button, .primary-action { border: 1px solid #087a57; background: #087a57; color: #ffffff; }
.secondary-button { border: 1px solid #aeb9b3; color: #17201c; background: #ffffff; }
button:disabled { opacity: .55; cursor: wait; }
.secondary-action { border: 1px solid #aeb9b3; color: #17201c; background: #ffffff; }
.status-band, .error-band { padding: 18px 0; border-bottom: 1px solid #dbe2de; }
.status-band { background: #eaf4ef; }
.status-row { display: grid; grid-template-columns: minmax(120px, 280px) 1fr; gap: 16px; align-items: center; }
progress { width: 100%; accent-color: #087a57; }
.error-band { background: #fff1ef; color: #8e261e; }
.error-band p { margin: 6px 0 0; }
.result-band { padding: 32px 0 48px; }
.result-grid { display: grid; grid-template-columns: minmax(0, 1.45fr) minmax(280px, .8fr); gap: 28px; align-items: start; }
.media-viewer { min-height: 320px; background: #101412; display: grid; place-items: center; overflow: hidden; border-radius: 6px; }
video { display: block; width: 100%; max-height: 600px; }
.media-details { padding-top: 4px; }
.eyebrow { color: #087a57; font-size: 13px; font-weight: 700; }
h2 { margin: 8px 0 22px; font-size: 22px; line-height: 1.4; overflow-wrap: anywhere; }
dl { margin: 0; border-top: 1px solid #dbe2de; }
dl div { display: grid; grid-template-columns: 96px 1fr; gap: 12px; padding: 12px 0; border-bottom: 1px solid #dbe2de; }
dt { color: #66736d; }
dd { margin: 0; overflow-wrap: anywhere; }
.download-actions { display: flex; gap: 10px; flex-wrap: wrap; margin-top: 22px; }
footer { padding: 20px 16px 32px; color: #66736d; text-align: center; font-size: 12px; }
[hidden] { display: none !important; }
@media (max-width: 760px) {
  .input-band { padding-top: 28px; }
  h1 { font-size: 24px; }
  .input-actions { align-items: stretch; flex-direction: column; }
  .input-actions button { width: 100%; }
  .upload-row { grid-template-columns: 1fr; align-items: stretch; }
  .status-row, .result-grid { grid-template-columns: 1fr; }
  .media-viewer { min-height: 220px; }
}
```

- [ ] **Step 5: 创建安全 DOM 更新和轮询逻辑**

Create `app/static/app.js`:

```javascript
const input = document.querySelector("#source-input");
const button = document.querySelector("#parse-button");
const uploadButton = document.querySelector("#upload-button");
const videoFile = document.querySelector("#video-file");
const statusPanel = document.querySelector("#status-panel");
const errorPanel = document.querySelector("#error-panel");
const resultPanel = document.querySelector("#result-panel");
const progress = document.querySelector("#task-progress");
const statusText = document.querySelector("#status-text");

const states = {
  queued: [10, "任务已创建"],
  parsing: [30, "正在解析视频信息"],
  downloading: [65, "正在下载可用媒体"],
  merging: [85, "正在合并音视频"],
};

function showError(message) {
  statusPanel.hidden = true;
  resultPanel.hidden = true;
  errorPanel.hidden = false;
  document.querySelector("#error-text").textContent = message;
  button.disabled = false;
}

function showResult(job) {
  statusPanel.hidden = true;
  errorPanel.hidden = true;
  resultPanel.hidden = false;
  const platformNames = {douyin: "抖音", bilibili: "B 站", upload: "本地视频"};
  document.querySelector("#platform-label").textContent = platformNames[job.platform] || "视频";
  document.querySelector("#video-title").textContent = job.title || "未命名视频";
  document.querySelector("#video-author").textContent = job.author || "-";
  document.querySelector("#video-duration").textContent = job.duration ? `${Math.round(job.duration)} 秒` : "-";
  document.querySelector("#video-qualities").textContent = job.qualities.length ? job.qualities.map(value => `${value}p`).join("、") : "平台默认";
  const video = document.querySelector("#video-preview");
  video.src = job.video_url;
  const videoDownload = document.querySelector("#video-download");
  videoDownload.href = job.video_url;
  const coverDownload = document.querySelector("#cover-download");
  coverDownload.hidden = !job.cover_url;
  if (job.cover_url) coverDownload.href = job.cover_url;
  button.disabled = false;
}

async function poll(jobId) {
  const response = await fetch(`/api/jobs/${jobId}`);
  if (!response.ok) return showError("任务状态读取失败");
  const job = await response.json();
  if (job.status === "completed") return showResult(job);
  if (job.status === "failed") return showError(job.error_message || "解析失败");
  const [value, label] = states[job.status] || states.queued;
  progress.value = value;
  statusText.textContent = label;
  window.setTimeout(() => poll(jobId), 1000);
}

button.addEventListener("click", async () => {
  const inputText = input.value.trim();
  if (!inputText) return showError("请粘贴视频链接或分享文案");
  button.disabled = true;
  errorPanel.hidden = true;
  resultPanel.hidden = true;
  statusPanel.hidden = false;
  progress.value = 5;
  statusText.textContent = "正在创建任务";
  try {
    const response = await fetch("/api/jobs", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({input_text: inputText}),
    });
    const payload = await response.json();
    if (!response.ok) return showError(payload.detail || "链接无法识别");
    await poll(payload.id);
  } catch (_error) {
    showError("无法连接服务器，请稍后重试");
  }
});

uploadButton.addEventListener("click", async () => {
  const file = videoFile.files[0];
  if (!file) return showError("请选择本地视频文件");
  uploadButton.disabled = true;
  errorPanel.hidden = true;
  resultPanel.hidden = true;
  statusPanel.hidden = false;
  progress.value = 30;
  statusText.textContent = "正在上传视频";
  const body = new FormData();
  body.append("file", file);
  try {
    const response = await fetch("/api/uploads", {method: "POST", body});
    const payload = await response.json();
    if (!response.ok) return showError(payload.detail || "上传失败");
    showResult(payload);
  } catch (_error) {
    showError("无法连接服务器，请稍后重试");
  } finally {
    uploadButton.disabled = false;
  }
});
```

- [ ] **Step 6: 运行 API 和模板测试**

Run: `python -m pytest tests/test_api.py -q`

Expected: all API tests pass.

- [ ] **Step 7: 提交前端工作台**

```powershell
git add app/templates/index.html app/static/app.js app/static/styles.css tests/test_api.py
git commit -m "feat: add video parsing workspace"
```

### Task 9: 添加启动检查、文档和端到端验收

**Files:**
- Modify: `app/config.py`
- Modify: `app/main.py`
- Create: `tests/test_live_extraction.py`
- Create: `README.md`
- Create: `run.ps1`

- [ ] **Step 1: 写 FFmpeg 探测测试**

Append to `tests/test_config.py`:

```python
from app.config import find_ffmpeg


def test_find_ffmpeg_accepts_configured_executable(tmp_path: Path):
    executable = tmp_path / "ffmpeg.exe"
    executable.write_bytes(b"")

    assert find_ffmpeg(str(executable)) == str(executable)
```

- [ ] **Step 2: 实现 FFmpeg 探测**

Append to `app/config.py`:

```python
import shutil


def find_ffmpeg(configured: str | None) -> str | None:
    if configured:
        path = Path(configured)
        if path.is_file():
            return str(path)
        directory_candidate = path / "ffmpeg.exe"
        if directory_candidate.is_file():
            return str(directory_candidate)
        return None
    return shutil.which("ffmpeg")
```

In `app/main.py`, replace the config import and extractor construction with:

```python
from app.config import Settings, find_ffmpeg

# Inside create_app, after settings is assigned:
ffmpeg_path = find_ffmpeg(settings.ffmpeg_path)
extractor = YtDlpExtractor(ffmpeg_path)
```

After `app.state.runner = runner`, add:

```python
app.state.ffmpeg_available = ffmpeg_path is not None
```

Do not block application startup: single-stream downloads can still work, while B 站合并 failures use the existing `FFMPEG_MISSING` error.

- [ ] **Step 3: 写可选的真实链接测试**

Create `tests/test_live_extraction.py`:

```python
import os

import pytest

from app.domain import Platform
from app.extractor import YtDlpExtractor
from app.url_parser import parse_input


@pytest.mark.live
@pytest.mark.parametrize(
    ("environment_name", "expected_platform"),
    [
        ("TEST_DOUYIN_URL", Platform.DOUYIN),
        ("TEST_BILIBILI_URL", Platform.BILIBILI),
    ],
)
def test_public_resource_can_be_probed(environment_name, expected_platform):
    url = os.getenv(environment_name)
    if not url:
        pytest.skip(f"未设置 {environment_name}")
    parsed = parse_input(url)
    metadata = YtDlpExtractor().probe(parsed)

    assert parsed.platform is expected_platform
    assert metadata.title
```

- [ ] **Step 4: 写启动脚本**

Create `run.ps1`:

```powershell
$ErrorActionPreference = "Stop"
$python = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $python)) {
    throw "未找到 .venv，请先运行：python -m venv .venv；.venv\Scripts\python.exe -m pip install -e '.[dev]'"
}
& $python -m uvicorn app.main:app --host 127.0.0.1 --port 8001
```

- [ ] **Step 5: 写运行和边界文档**

Create `README.md` with these exact sections and commands:

````markdown
# 视频素材解析

支持抖音和 B 站公开链接及分享文案解析，下载平台公开提供的原始可用媒体流。

## 环境

- Python 3.11+
- FFmpeg（B 站分离音视频合并需要）

## 安装

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -e ".[dev]"
```

FFmpeg 不在 PATH 时：

```powershell
$env:APP_FFMPEG_PATH = "C:\ffmpeg\bin"
```

## 启动

```powershell
.\run.ps1
```

打开 `http://127.0.0.1:8001`。

## 测试

```powershell
.venv\Scripts\python.exe -m pytest -q
$env:TEST_DOUYIN_URL = "公开抖音测试链接"
$env:TEST_BILIBILI_URL = "公开 B 站测试链接"
.venv\Scripts\python.exe -m pytest -m live -q
```

## 使用边界

只处理公开可访问或用户已获得授权的内容；不移除作者嵌入画面的水印，不绕过付费、私密、会员或 DRM 限制。
````

- [ ] **Step 6: 运行全部离线测试**

Run:

```powershell
python -m pytest -m "not live" -q
```

Expected: all tests pass, live tests are deselected.

- [ ] **Step 7: 使用公开测试链接验证平台解析**

Run after setting fresh public URLs:

```powershell
python -m pytest -m live -q
```

Expected: two live probe tests pass, or an access-restriction error is recorded with its exact platform message for follow-up.

- [ ] **Step 8: 启动开发服务器并进行浏览器验收**

Run:

```powershell
.\run.ps1
```

Verify with Playwright at desktop `1440x900` and mobile `390x844`:

- 页面首屏直接显示链接输入工具，没有营销落地页。
- 输入区、状态条、视频预览和下载操作不重叠。
- 长标题可换行，不撑破结果区域。
- 使用无效链接时显示可读错误。
- 使用公开 B 站测试链接时下载文件音画同步。
- 使用公开抖音测试链接时下载内容不包含平台额外叠加水印（若平台公开流本身可用）。

- [ ] **Step 9: 提交启动和验收能力**

```powershell
git add app/config.py app/main.py tests/test_config.py tests/test_live_extraction.py README.md run.ps1
git commit -m "docs: add setup and live verification"
```

## 最终验证

- [ ] Run `python -m pytest -m "not live" -q` and confirm zero failures.
- [ ] Run `git status --short` and confirm only intentionally uncommitted runtime files are ignored.
- [ ] Run the server and confirm `GET /`, `POST /api/jobs`, `GET /api/jobs/{id}` and artifact downloads work.
- [ ] Capture desktop and mobile screenshots and visually inspect layout, text overflow and video framing.
- [ ] Record the exact yt-dlp version, FFmpeg version and public test URLs used for acceptance.
