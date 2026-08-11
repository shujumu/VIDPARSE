# 视频提取器稳定使用包 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 增加 7 天任务历史、操作级失败重试、本地视频音频/转写、逐句 SRT、复制与删除功能。

**Architecture:** 继续使用单个 SQLite `jobs` 表和任务目录。任务级状态只负责解析及主媒体生命周期，音频和转写错误单独持久化；转写服务返回全文与分段，任务执行器同时写入 TXT/SRT。历史和删除通过 FastAPI 暴露，前端使用现有原生 JavaScript 渲染。

**Tech Stack:** Python 3.12、FastAPI、SQLite、yt-dlp、FFmpeg、faster-whisper、原生 HTML/CSS/JavaScript、pytest。

---

### Task 1: 任务历史、迁移与删除

**Files:**
- Modify: `app/config.py`
- Modify: `app/job_store.py`
- Modify: `app/storage.py`
- Test: `tests/test_config.py`
- Test: `tests/test_job_store.py`
- Test: `tests/test_storage.py`

- [ ] **Step 1: 写失败测试**：断言默认 `job_ttl_hours == 168`；旧数据库迁移后存在 `audio_error`、`transcription_error`、`transcript_segments`、`srt_filename`；`list_recent()` 按时间倒序；`list_expired(ttl_hours)` 同时返回有目录和无目录的过期任务；`delete()` 和 `delete_many()` 删除记录；`Storage.delete_job()` 删除指定任务目录且目录缺失时幂等。
- [ ] **Step 2: 运行红灯测试**：`\.venv\Scripts\python.exe -m pytest tests/test_config.py tests/test_job_store.py tests/test_storage.py -q`，预期因字段和方法缺失失败。
- [ ] **Step 3: 最小实现**：将默认保留期改为 `168`；为 `JobRecord`、建表和迁移增加四个字段；JSON 编解码 `transcript_segments`；实现 `list_recent(limit=20)`、`list_expired(ttl_hours)`、`delete(job_id)`、`delete_many(job_ids)` 和 `Storage.delete_job(job_id)`。
- [ ] **Step 4: 运行绿灯测试**：重复 Step 2 命令，预期全部通过。
- [ ] **Step 5: 提交**：`git add app/config.py app/job_store.py app/storage.py tests/test_config.py tests/test_job_store.py tests/test_storage.py; git commit -m "feat: add task history persistence"`。

### Task 2: 分段转写与 SRT

**Files:**
- Modify: `app/transcription.py`
- Modify: `app/task_runner.py`
- Test: `tests/test_transcription.py`
- Test: `tests/test_task_runner.py`

- [ ] **Step 1: 写失败测试**：定义两段带 `start/end/text` 的模拟 Whisper 结果，断言 `TranscriptionResult.text`、分段列表以及 SRT 输出：

```text
1
00:00:00,000 --> 00:00:01,250
第一句。

2
00:00:01,250 --> 00:00:03,000
第二句。
```

- [ ] **Step 2: 运行红灯测试**：`\.venv\Scripts\python.exe -m pytest tests/test_transcription.py tests/test_task_runner.py -q`，预期因返回值仍为字符串和 SRT 缺失失败。
- [ ] **Step 3: 最小实现**：新增 `TranscriptSegment`、`TranscriptionResult` 和 `format_srt(result)`；`WhisperTranscriber.transcribe()` 返回结果对象；任务执行器写入 `transcript.txt`、`transcript.srt` 并保存分段 JSON 和两个文件名。
- [ ] **Step 4: 运行绿灯测试**：重复 Step 2 命令，预期全部通过。
- [ ] **Step 5: 提交**：`git add app/transcription.py app/task_runner.py tests/test_transcription.py tests/test_task_runner.py; git commit -m "feat: export sentence-level subtitles"`。

### Task 3: 本地视频音频提取和转写

**Files:**
- Modify: `app/extractor.py`
- Modify: `app/task_runner.py`
- Modify: `app/main.py`
- Test: `tests/test_extractor.py`
- Test: `tests/test_task_runner.py`
- Test: `tests/test_api.py`

- [ ] **Step 1: 写失败测试**：本地上传任务调用音频接口时，FFmpeg 参数包含 `-vn -c:a aac` 并生成 `audio.m4a`；转写接口复用该音频；缺少 FFmpeg 时返回 `FFMPEG_MISSING`。
- [ ] **Step 2: 运行红灯测试**：`\.venv\Scripts\python.exe -m pytest tests/test_extractor.py tests/test_task_runner.py tests/test_api.py -q`。
- [ ] **Step 3: 最小实现**：增加 `extract_local_audio(video_path, job_dir)`；TaskRunner 根据 `Platform.UPLOAD` 从任务目录读取 `video_filename`，其他平台继续使用 URL；API 允许上传任务调用音频和转写接口。
- [ ] **Step 4: 运行绿灯测试**：重复 Step 2 命令，预期全部通过。
- [ ] **Step 5: 提交**：`git add app/extractor.py app/task_runner.py app/main.py tests/test_extractor.py tests/test_task_runner.py tests/test_api.py; git commit -m "feat: process audio from local uploads"`。

### Task 4: 操作级失败恢复

**Files:**
- Modify: `app/job_store.py`
- Modify: `app/task_runner.py`
- Modify: `app/main.py`
- Test: `tests/test_job_store.py`
- Test: `tests/test_task_runner.py`
- Test: `tests/test_api.py`

- [ ] **Step 1: 写失败测试**：音频失败后任务恢复为 `ready` 或 `completed`、保留元数据/视频并写入 `audio_error`；转写失败保留音频并写入 `transcription_error`；第二次提交清空对应错误并成功；同一操作并发提交返回 409。
- [ ] **Step 2: 运行红灯测试**：`\.venv\Scripts\python.exe -m pytest tests/test_job_store.py tests/test_task_runner.py tests/test_api.py -q`。
- [ ] **Step 3: 最小实现**：实现原子 `claim_action(job_id, target_status)`；TaskRunner 捕获操作错误后恢复先前可用状态，不调用任务级 `_fail()`；API payload 返回两个错误字段，重试前清空对应字段。
- [ ] **Step 4: 运行绿灯测试**：重复 Step 2 命令，预期全部通过。
- [ ] **Step 5: 提交**：`git add app/job_store.py app/task_runner.py app/main.py tests/test_job_store.py tests/test_task_runner.py tests/test_api.py; git commit -m "fix: preserve results after action failures"`。

### Task 5: 历史、复制、SRT 和删除界面

**Files:**
- Modify: `app/main.py`
- Modify: `app/templates/index.html`
- Modify: `app/static/app.js`
- Modify: `app/static/styles.css`
- Test: `tests/test_api.py`

- [ ] **Step 1: 写失败测试**：`GET /api/jobs` 返回倒序历史；`DELETE /api/jobs/{id}` 删除数据库和目录；主页包含 `history-list`、`copy-transcript`、`srt-download`、`delete-job` 控件；操作失败 payload 保留已有 URL。
- [ ] **Step 2: 运行红灯测试**：`\.venv\Scripts\python.exe -m pytest tests/test_api.py -q`。
- [ ] **Step 3: 最小后端实现**：增加历史和删除 API；应用启动时先调用 `list_expired()`，逐个删除任务目录后调用 `delete_many()`；payload 增加 SRT URL、分段和操作错误。
- [ ] **Step 4: 最小前端实现**：页面加载历史；点击历史恢复任务；复制全文使用 Clipboard API；下载 SRT；删除前使用浏览器确认框；操作失败只更新对应错误区域并显示重试按钮。
- [ ] **Step 5: 前端和接口验证**：运行 `\.venv\Scripts\python.exe -m pytest tests/test_api.py -q` 与 `node --check app/static/app.js`，预期全部通过。
- [ ] **Step 6: 提交**：`git add app/main.py app/templates/index.html app/static/app.js app/static/styles.css tests/test_api.py; git commit -m "feat: add recoverable task history UI"`。

### Task 6: 文档和最终验收

**Files:**
- Modify: `README.md`

- [ ] **Step 1: 更新使用说明**：记录 7 天历史、手动删除、本地上传音频/转写、TXT/SRT、CPU 降级和失败重试。
- [ ] **Step 2: 自动验证**：运行 `\.venv\Scripts\python.exe -m pytest -m "not live" -q`、`\.venv\Scripts\python.exe -m compileall -q app`、`node --check app/static/app.js`、`\.venv\Scripts\python.exe -m pip check` 和 `git diff --check`。
- [ ] **Step 3: 运行验收**：重启 `127.0.0.1:8001`；验证页面 HTTP 200、历史控件存在；上传短视频并完成 M4A、TXT、SRT；删除任务后文件不可访问。
- [ ] **Step 4: 提交**：`git add README.md; git commit -m "docs: explain stability features"`。
