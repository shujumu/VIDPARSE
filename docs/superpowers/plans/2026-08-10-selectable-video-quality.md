# Selectable Video Quality Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 将视频任务改成“先解析元数据，再由用户选择清晰度并下载”的两阶段流程。

**Architecture:** FastAPI 创建任务后只提交探测阶段，任务进入新增的 `ready` 状态。下载接口验证清晰度，并通过 SQLite 条件更新原子地将任务从 `ready` 抢占为 `downloading`，随后提交独立下载阶段；前端在 `ready` 时渲染单选按钮组，在 `completed` 时再显示播放器和文件操作。

**Tech Stack:** Python 3.12、FastAPI、SQLite、yt-dlp、原生 HTML/CSS/JavaScript、pytest、Playwright

---

## 文件结构

- Modify: `app/domain.py`：增加 `ready` 任务状态。
- Modify: `app/job_store.py`：持久化所选清晰度、兼容旧库迁移、原子抢占下载。
- Modify: `app/task_runner.py`：把元数据探测和媒体下载拆为两个后台入口。
- Modify: `app/main.py`：增加下载请求模型、API 和响应字段。
- Modify: `app/templates/index.html`：增加画质单选区和下载所选画质按钮。
- Modify: `app/static/app.js`：处理 `ready` 状态、选择画质并启动下载。
- Modify: `app/static/styles.css`：清晰度按钮组及结果阶段响应式样式。
- Modify: `tests/test_job_store.py`、`tests/test_task_runner.py`、`tests/test_api.py`：覆盖迁移、两阶段流程、接口校验和页面控件。
- Modify: `README.md`：说明新的使用流程。

### Task 1: 持久化 ready 状态和所选清晰度

**Files:**
- Modify: `app/domain.py`
- Modify: `app/job_store.py`
- Test: `tests/test_job_store.py`

- [ ] **Step 1: 写入失败的状态、迁移和原子抢占测试**

在 `tests/test_job_store.py` 增加：

```python
import sqlite3


def test_claim_download_is_atomic_and_persists_quality(tmp_path: Path):
    store = JobStore(tmp_path / "jobs.db")
    store.initialize()
    store.create("job-1", "https://b23.tv/abc", Platform.BILIBILI)
    store.update("job-1", status=JobStatus.READY)

    assert store.claim_download("job-1", "720") is True
    assert store.claim_download("job-1", "1080") is False
    job = store.get("job-1")
    assert job is not None
    assert job.status is JobStatus.DOWNLOADING
    assert job.selected_quality == "720"


def test_initialize_migrates_existing_database(tmp_path: Path):
    db_path = tmp_path / "jobs.db"
    with sqlite3.connect(db_path) as connection:
        connection.execute(
            """
            CREATE TABLE jobs (
                id TEXT PRIMARY KEY, source_url TEXT NOT NULL,
                platform TEXT NOT NULL, status TEXT NOT NULL,
                title TEXT, author TEXT, duration REAL,
                qualities TEXT NOT NULL DEFAULT '[]',
                video_filename TEXT, cover_filename TEXT,
                error_code TEXT, error_message TEXT,
                created_at TEXT NOT NULL, updated_at TEXT NOT NULL
            )
            """
        )

    JobStore(db_path).initialize()

    with sqlite3.connect(db_path) as connection:
        columns = {row[1] for row in connection.execute("PRAGMA table_info(jobs)")}
    assert "selected_quality" in columns
```

- [ ] **Step 2: 运行测试并确认失败原因正确**

Run: `.venv\Scripts\python.exe -m pytest tests/test_job_store.py -q`

Expected: FAIL，错误表明 `READY`、`claim_download` 或 `selected_quality` 尚不存在。

- [ ] **Step 3: 实现领域状态、字段和兼容迁移**

在 `app/domain.py` 的 `JobStatus` 增加：

```python
READY = "ready"
```

在 `JobRecord` 增加 `selected_quality: str | None`，将 `selected_quality` 加入 `_UPDATABLE_FIELDS`，新表 DDL 增加 `selected_quality TEXT`。在 `initialize()` 的建表语句后加入：

```python
columns = {row[1] for row in connection.execute("PRAGMA table_info(jobs)")}
if "selected_quality" not in columns:
    connection.execute("ALTER TABLE jobs ADD COLUMN selected_quality TEXT")
```

在 `get()` 构造 `JobRecord` 时传入：

```python
selected_quality=row["selected_quality"],
```

- [ ] **Step 4: 实现原子抢占方法**

在 `JobStore` 增加：

```python
def claim_download(self, job_id: str, quality: str) -> bool:
    now = datetime.now(timezone.utc).isoformat()
    with self._connect() as connection:
        cursor = connection.execute(
            """
            UPDATE jobs
            SET status = ?, selected_quality = ?, updated_at = ?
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
```

- [ ] **Step 5: 运行测试并提交**

```powershell
.venv\Scripts\python.exe -m pytest tests/test_job_store.py -q
git add app/domain.py app/job_store.py tests/test_job_store.py
git commit -m "feat: persist selected video quality"
```

Expected: 存储测试全部通过，提交成功。

### Task 2: 将后台任务拆成探测和下载阶段

**Files:**
- Modify: `app/task_runner.py`
- Test: `tests/test_task_runner.py`

- [ ] **Step 1: 写探测止于 ready 的失败测试**

把测试提取器记录下载参数，并增加：

```python
class SuccessfulExtractor:
    def __init__(self):
        self.downloaded_quality = None

    def probe(self, _parsed):
        return MediaMetadata("标题", "作者", 10, None, [1080, 720])

    def download(self, _url, job_dir, quality="best"):
        self.downloaded_quality = quality
        path = job_dir / "video.mp4"
        path.write_bytes(b"video")
        return path

    def find_cover(self, _job_dir):
        return None


def test_probe_task_stops_at_ready_without_downloading(tmp_path: Path):
    extractor = SuccessfulExtractor()
    runner, store = make_runner(tmp_path, extractor)
    parsed = ParsedInput("https://b23.tv/abc", Platform.BILIBILI)
    store.create("job-1", parsed.url, parsed.platform)

    runner.submit_probe("job-1", parsed)

    job = store.get("job-1")
    assert job is not None
    assert job.status is JobStatus.READY
    assert job.video_filename is None
    assert job.qualities == [1080, 720]
    assert extractor.downloaded_quality is None
```

- [ ] **Step 2: 写下载阶段使用所选画质的失败测试**

```python
def test_download_task_uses_selected_quality(tmp_path: Path):
    extractor = SuccessfulExtractor()
    runner, store = make_runner(tmp_path, extractor)
    parsed = ParsedInput("https://b23.tv/abc", Platform.BILIBILI)
    store.create("job-1", parsed.url, parsed.platform)
    store.update("job-1", status=JobStatus.READY, qualities=[1080, 720])
    assert store.claim_download("job-1", "720")

    runner.submit_download("job-1", parsed.url, "720")

    job = store.get("job-1")
    assert job is not None
    assert job.status is JobStatus.COMPLETED
    assert job.video_filename == "video.mp4"
    assert extractor.downloaded_quality == "720"
```

将现有失败探测用例中的 `runner.submit("job-2", parsed)` 改为 `runner.submit_probe("job-2", parsed)`，并保留原错误码和用户提示断言。

- [ ] **Step 3: 运行测试并确认旧单阶段实现失败**

Run: `.venv\Scripts\python.exe -m pytest tests/test_task_runner.py -q`

Expected: FAIL，因为 `submit_probe` 和 `submit_download` 尚不存在。

- [ ] **Step 4: 实现两个任务入口和共用失败处理**

在 `app/task_runner.py` 用以下职责拆分现有 `_run`：

```python
def submit_probe(self, job_id: str, parsed: ParsedInput) -> None:
    self.executor.submit(self._probe, job_id, parsed)

def _probe(self, job_id: str, parsed: ParsedInput) -> None:
    try:
        self.store.update(job_id, status=JobStatus.PARSING)
        metadata = self.extractor.probe(parsed)
        self.store.update(
            job_id,
            title=metadata.title,
            author=metadata.author,
            duration=metadata.duration,
            qualities=metadata.qualities,
            status=JobStatus.READY,
        )
    except ExtractorError as exc:
        self._fail(job_id, exc.code, exc.user_message)
    except Exception:
        logger.exception("Unexpected error while probing job %s", job_id)
        self._fail(job_id, "INTERNAL_ERROR", "服务器处理失败，请稍后重试")

def submit_download(self, job_id: str, url: str, quality: str) -> None:
    self.executor.submit(self._download, job_id, url, quality)

def _download(self, job_id: str, url: str, quality: str) -> None:
    try:
        job_dir = self.storage.create_job_dir(job_id)
        video_path = self.extractor.download(url, job_dir, quality)
        cover_path = self.extractor.find_cover(job_dir)
        self.store.update(
            job_id,
            status=JobStatus.COMPLETED,
            video_filename=video_path.name,
            cover_filename=cover_path.name if cover_path else None,
        )
    except ExtractorError as exc:
        self._fail(job_id, exc.code, exc.user_message)
    except Exception:
        logger.exception("Unexpected error while downloading job %s", job_id)
        self._fail(job_id, "INTERNAL_ERROR", "服务器处理失败，请稍后重试")

def _fail(self, job_id: str, code: str, message: str) -> None:
    self.store.update(
        job_id,
        status=JobStatus.FAILED,
        error_code=code,
        error_message=message,
    )
```

- [ ] **Step 5: 运行测试并提交**

```powershell
.venv\Scripts\python.exe -m pytest tests/test_task_runner.py -q
git add app/task_runner.py tests/test_task_runner.py
git commit -m "feat: split probing from media download"
```

Expected: 任务测试全部通过，提交成功。

### Task 3: 增加指定画质下载 API

**Files:**
- Modify: `app/main.py`
- Test: `tests/test_api.py`

- [ ] **Step 1: 写合法画质、非法画质、重复提交和平台默认测试**

为 `tests/test_api.py` 增加以下辅助函数，并用后面的两阶段测试替换现有 `test_create_job_and_read_completed_result`：

```python
def make_selectable_app(tmp_path: Path, qualities: list[int]):
    app = create_app(Settings(data_dir=tmp_path), run_jobs_inline=True)
    selected: list[str] = []
    app.state.runner.extractor.probe = lambda _parsed: type(
        "Metadata",
        (),
        {
            "title": "示例",
            "author": "作者",
            "duration": 3,
            "qualities": qualities,
        },
    )()

    def fake_download(_url, job_dir, quality="best"):
        selected.append(quality)
        path = job_dir / "video.mp4"
        path.write_bytes(b"video")
        return path

    app.state.runner.extractor.download = fake_download
    app.state.runner.extractor.find_cover = lambda _job_dir: None
    return app, selected
```

```python
def test_job_waits_for_quality_then_downloads_selected_format(tmp_path: Path):
    app, selected = make_selectable_app(tmp_path, [1080, 720])
    with TestClient(app) as client:
        created = client.post(
            "/api/jobs", json={"input_text": "https://b23.tv/abc"}
        ).json()
        assert created["status"] == "ready"
        assert created["video_url"] is None
        response = client.post(
            f"/api/jobs/{created['id']}/download",
            json={"quality": "720"},
        )
    assert response.status_code == 202
    assert response.json()["status"] == "completed"
    assert response.json()["selected_quality"] == "720"
    assert selected == ["720"]


def test_download_rejects_unavailable_quality(tmp_path: Path):
    app, _ = make_selectable_app(tmp_path, [1080, 720])
    with TestClient(app) as client:
        job = client.post(
            "/api/jobs", json={"input_text": "https://b23.tv/abc"}
        ).json()
        response = client.post(
            f"/api/jobs/{job['id']}/download", json={"quality": "480"}
        )
    assert response.status_code == 422


def test_download_rejects_second_submission(tmp_path: Path):
    app, _ = make_selectable_app(tmp_path, [720])
    with TestClient(app) as client:
        job = client.post(
            "/api/jobs", json={"input_text": "https://b23.tv/abc"}
        ).json()
        first = client.post(
            f"/api/jobs/{job['id']}/download", json={"quality": "720"}
        )
        second = client.post(
            f"/api/jobs/{job['id']}/download", json={"quality": "720"}
        )
    assert first.status_code == 202
    assert second.status_code == 409


def test_platform_default_quality_uses_best(tmp_path: Path):
    app, selected = make_selectable_app(tmp_path, [])
    with TestClient(app) as client:
        job = client.post(
            "/api/jobs", json={"input_text": "https://b23.tv/abc"}
        ).json()
        response = client.post(
            f"/api/jobs/{job['id']}/download", json={"quality": "best"}
        )
    assert response.status_code == 202
    assert selected == ["best"]
```

- [ ] **Step 2: 运行 API 测试并确认失败原因正确**

Run: `.venv\Scripts\python.exe -m pytest tests/test_api.py -q`

Expected: FAIL，下载接口返回 `404`，创建任务仍直接完成下载。

- [ ] **Step 3: 实现请求模型、响应字段和下载接口**

在 `app/main.py` 增加：

```python
class DownloadJobRequest(BaseModel):
    quality: str = Field(pattern=r"^(best|[1-9][0-9]{1,4})$")
```

`job_payload()` 增加 `"selected_quality": job.selected_quality`，创建任务改为 `runner.submit_probe(job_id, parsed)`。增加路由：

```python
@app.post("/api/jobs/{job_id}/download", status_code=202)
async def start_download(job_id: str, request: DownloadJobRequest):
    job = store.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="任务不存在")
    if job.status is not JobStatus.READY:
        raise HTTPException(status_code=409, detail="任务当前不能开始下载")
    allowed = {str(value) for value in job.qualities} or {"best"}
    if request.quality not in allowed:
        raise HTTPException(status_code=422, detail="所选清晰度不可用")
    if not store.claim_download(job_id, request.quality):
        raise HTTPException(status_code=409, detail="下载任务已经开始")
    runner.submit_download(job_id, job.source_url, request.quality)
    current = store.get(job_id)
    assert current is not None
    return job_payload(current)
```

- [ ] **Step 4: 运行 API、全部离线测试并提交**

```powershell
.venv\Scripts\python.exe -m pytest tests/test_api.py -q
.venv\Scripts\python.exe -m pytest -m "not live" -q
git add app/main.py tests/test_api.py
git commit -m "feat: download selected video quality"
```

Expected: 测试全部通过，提交成功。

### Task 4: 实现清晰度选择界面

**Files:**
- Modify: `app/templates/index.html`
- Modify: `app/static/app.js`
- Modify: `app/static/styles.css`
- Test: `tests/test_api.py`

- [ ] **Step 1: 写页面控件失败测试**

在 `test_homepage_contains_tool_controls` 增加：

```python
assert 'id="quality-options"' in response.text
assert 'id="quality-download"' in response.text
assert '下载所选画质' in response.text
```

- [ ] **Step 2: 运行页面测试并确认失败**

Run: `.venv\Scripts\python.exe -m pytest tests/test_api.py::test_homepage_contains_tool_controls -q`

Expected: FAIL，因为控件尚不存在。

- [ ] **Step 3: 增加分阶段结果结构**

在 `app/templates/index.html` 给播放器容器增加 `id="media-viewer"` 和 `hidden`。清晰度行替换为：

```html
<div id="quality-row">
  <dt>清晰度</dt>
  <dd>
    <div id="quality-options" class="quality-options" role="radiogroup"></div>
    <span id="selected-quality" hidden></span>
  </dd>
</div>
```

在最终文件操作前增加：

```html
<button id="quality-download" class="primary-action" type="button" hidden>
  下载所选画质
</button>
```

- [ ] **Step 4: 实现 ready 状态和画质提交逻辑**

在 `app/static/app.js` 增加：

```javascript
let currentJobId = null;

function renderQualityOptions(job) {
  const values = job.qualities.length ? job.qualities.map(String) : ["best"];
  const container = document.querySelector("#quality-options");
  container.replaceChildren();
  values.forEach((value, index) => {
    const label = document.createElement("label");
    label.className = "quality-option";
    const radio = document.createElement("input");
    radio.type = "radio";
    radio.name = "quality";
    radio.value = value;
    radio.checked = index === 0;
    const text = document.createElement("span");
    text.textContent = value === "best" ? "平台默认" : `${value}p`;
    label.append(radio, text);
    container.append(label);
  });
}

async function startSelectedDownload() {
  const selected = document.querySelector('input[name="quality"]:checked');
  if (!selected || !currentJobId) return showError("请选择清晰度");
  const radios = document.querySelectorAll('input[name="quality"]');
  qualityDownload.disabled = true;
  radios.forEach((radio) => { radio.disabled = true; });
  try {
    const response = await fetch(`/api/jobs/${currentJobId}/download`, {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({quality: selected.value}),
    });
    const payload = await response.json();
    if (!response.ok) {
      showQualityError(payload.detail || "无法开始下载");
      return;
    }
    statusPanel.hidden = false;
    progress.value = 65;
    statusText.textContent = "正在下载所选画质";
    await poll(currentJobId);
  } catch (_error) {
    showQualityError("无法连接服务器，请稍后重试");
  }
}

function showQualityError(message) {
  statusPanel.hidden = true;
  errorPanel.hidden = false;
  resultPanel.hidden = false;
  document.querySelector("#error-text").textContent = message;
  qualityDownload.disabled = false;
  document.querySelectorAll('input[name="quality"]').forEach((radio) => {
    radio.disabled = false;
  });
}
```

在文件顶部获取新增元素：

```javascript
const mediaViewer = document.querySelector("#media-viewer");
const qualityRow = document.querySelector("#quality-row");
const qualityDownload = document.querySelector("#quality-download");
const videoDownload = document.querySelector("#video-download");
const coverDownload = document.querySelector("#cover-download");
```

用以下函数替换原 `showResult(job)`：

```javascript
function renderMetadata(job) {
  const platformNames = {douyin: "抖音", bilibili: "B 站", upload: "本地视频"};
  document.querySelector("#platform-label").textContent = platformNames[job.platform] || "视频";
  document.querySelector("#video-title").textContent = job.title || "未命名视频";
  document.querySelector("#video-author").textContent = job.author || "-";
  document.querySelector("#video-duration").textContent = job.duration
    ? `${Math.round(job.duration)} 秒`
    : "-";
}

function showReady(job) {
  currentJobId = job.id;
  statusPanel.hidden = true;
  errorPanel.hidden = true;
  resultPanel.hidden = false;
  mediaViewer.hidden = true;
  qualityRow.hidden = false;
  videoDownload.hidden = true;
  coverDownload.hidden = true;
  renderMetadata(job);
  renderQualityOptions(job);
  document.querySelector("#selected-quality").hidden = true;
  qualityDownload.hidden = false;
  qualityDownload.disabled = false;
  setBusy(false);
}

function showCompleted(job) {
  statusPanel.hidden = true;
  errorPanel.hidden = true;
  resultPanel.hidden = false;
  renderMetadata(job);
  qualityDownload.hidden = true;
  document.querySelector("#quality-options").replaceChildren();
  const selectedQuality = document.querySelector("#selected-quality");
  qualityRow.hidden = job.platform === "upload";
  selectedQuality.hidden = job.platform === "upload";
  if (job.platform !== "upload") {
    selectedQuality.textContent = job.selected_quality && job.selected_quality !== "best"
      ? `${job.selected_quality}p`
      : "平台默认";
  }
  mediaViewer.hidden = false;
  const video = document.querySelector("#video-preview");
  video.src = job.video_url;
  video.load();
  videoDownload.hidden = false;
  videoDownload.href = job.video_url;
  coverDownload.hidden = !job.cover_url;
  if (job.cover_url) coverDownload.href = job.cover_url;
  setBusy(false);
}
```

把 `poll()` 的完成判断改为：

```javascript
if (job.status === "ready") return showReady(job);
if (job.status === "completed") return showCompleted(job);
if (job.status === "failed") return showError(job.error_message || "解析失败");
```

注册按钮事件：

```javascript
qualityDownload.addEventListener("click", startSelectedDownload);
```

本地上传成功分支调用 `showCompleted(payload)`。

- [ ] **Step 5: 增加响应式按钮组样式**

在 `app/static/styles.css` 增加：

```css
.quality-options { display: flex; flex-wrap: wrap; gap: 8px; }
.quality-option input { position: absolute; opacity: 0; pointer-events: none; }
.quality-option span {
  display: inline-flex;
  min-height: 38px;
  align-items: center;
  padding: 0 14px;
  border: 1px solid #aebbb5;
  border-radius: 6px;
  background: #fff;
  cursor: pointer;
}
.quality-option input:checked + span {
  border-color: #087a57;
  background: #eaf4ef;
  color: #075f46;
  font-weight: 700;
}
.quality-option input:focus-visible + span {
  outline: 2px solid #087a57;
  outline-offset: 2px;
}
```

- [ ] **Step 6: 运行测试并提交**

```powershell
.venv\Scripts\python.exe -m pytest tests/test_api.py -q
.venv\Scripts\python.exe -m pytest -m "not live" -q
git add app/templates/index.html app/static/app.js app/static/styles.css tests/test_api.py
git commit -m "feat: choose quality before downloading"
```

Expected: 页面和全部离线测试通过，提交成功。

### Task 5: 文档和端到端验收

**Files:**
- Modify: `README.md`

- [ ] **Step 1: 更新使用流程**

在 `README.md` 增加：

```markdown
## 使用

1. 粘贴抖音或 B 站链接、分享文案并点击“开始解析”。
2. 等待标题和可用清晰度出现。
3. 选择一个清晰度并点击“下载所选画质”。
4. 下载完成后可预览视频，并保存视频或封面。

每个任务只下载一个清晰度；需要其他画质时重新解析链接。
```

- [ ] **Step 2: 运行最终自动验证**

```powershell
.venv\Scripts\python.exe -m pytest -m "not live" -q
.venv\Scripts\python.exe -m compileall -q app
git diff --check
```

Expected: 测试零失败，编译和差异检查退出码为 `0`。

- [ ] **Step 3: 运行 API 和浏览器验收**

使用有效 `APP_COOKIES_FILE` 启动服务，确认：

```text
POST /api/jobs                         -> ready，video_url 为空
POST /api/jobs/{id}/download           -> downloading 或 completed
GET  /api/jobs/{id}                    -> completed
GET  /api/jobs/{id}/video              -> 200
```

在 `1440x900` 和 `390x844` 检查：解析完成前不显示空播放器；画质按钮可换行、键盘可聚焦、选中态明显；快速双击只触发一个下载；完成后视频可播放；本地上传仍直接显示预览。

- [ ] **Step 4: 真实平台验收**

- 抖音：在有效 Cookie 条件下选择非最高画质，确认视频高度不超过目标值。
- B 站：选择一个画质，确认 FFmpeg 合并后音画可播放。
- 默认格式：平台未返回具体高度时显示“平台默认”并能下载。

- [ ] **Step 5: 提交文档收尾**

```powershell
git add README.md
git commit -m "docs: explain selectable quality workflow"
git status --short
```

Expected: 提交成功，工作区无意外未提交文件。
