"""Local file boundary for tool calls. The caller cannot pick a write path."""

from pathlib import Path
import re
from shutil import copyfileobj
from typing import Literal

from app.job_store import JobRecord
from app.service import VideoService, text_part

Artifact = Literal["title", "body", "cover", "video", "audio", "transcript", "srt"]


def import_local(service: VideoService, root: Path, path: str) -> JobRecord:
    if path.replace("\\", "/").startswith("//") or "\0" in path:
        raise ValueError("仅支持导入目录内的本地视频")
    relative = Path(path)
    if ":" in str(relative)[len(relative.drive):] or ".." in relative.parts:
        raise ValueError("不支持此文件路径")
    try:
        source = (root / relative).resolve(strict=True)
        if not source.is_relative_to(root) or not source.is_file():
            raise ValueError("文件必须在允许的导入目录内")
        with source.open("rb") as stream:
            return service.import_video(source.name, stream)
    except OSError as exc:
        raise ValueError("无法读取文件，请检查导入目录和文件名") from exc


def export_local(service: VideoService, root: Path, job_id: str, kind: Artifact) -> dict[str, object]:
    job = service.get(job_id)
    if kind in {"title", "body"}:
        content = text_part(job, kind).encode("utf-8")
        source = None
        suffix = ".txt"
    else:
        source = service.artifact(job_id, kind)
        suffix = source.suffix
    stem = re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", job.title or "VIDPARSE")[:48].strip(" .")
    name = f"{stem or 'VIDPARSE'}-{kind}-{job.id[:8]}"
    try:
        root.mkdir(parents=True, exist_ok=True)
        if root.resolve() != root:
            raise ValueError("导出目录已改变，请检查本机目录配置")
        for counter in range(1000):
            tail = f"-{counter}" if counter else ""
            target = root / f"{name}{tail}{suffix}"
            try:
                output = target.open("xb")
            except FileExistsError:
                continue
            try:
                with output:
                    if source is None:
                        output.write(content)
                    else:
                        with source.open("rb") as stream:
                            copyfileobj(stream, output, length=1024 * 1024)
            except OSError:
                target.unlink(missing_ok=True)
                raise
            return {"path": str(target), "kind": kind, "bytes": target.stat().st_size}
    except OSError as exc:
        raise ValueError("导出失败，请检查文件和输出目录是否可用") from exc
    raise ValueError("同名文件过多，请先整理导出目录")
