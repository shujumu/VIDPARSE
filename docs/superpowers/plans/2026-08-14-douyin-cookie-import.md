# Douyin Cookie Import Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add an explicit, local-only Netscape Cookie import flow so Douyin links that require fresh cookies can be parsed without reading browser databases.

**Architecture:** A focused `DouyinCookieStore` validates, filters, atomically stores, and deletes only Douyin-domain cookies under the platform data directory. FastAPI exposes status/import/delete endpoints and updates the existing `YtDlpExtractor` in-process; the browser UI offers import only for `LOGIN_REQUIRED`, retries the original input after success, and exposes persistent status/delete controls.

**Tech Stack:** Python 3.11+, FastAPI, yt-dlp, vanilla HTML/CSS/JavaScript, pytest, FastAPI TestClient, Playwright CLI for manual UI verification.

---

## File Map

- Create `app/douyin_cookies.py`: Netscape parsing, Douyin-domain filtering, atomic persistence, deletion.
- Create `tests/test_douyin_cookies.py`: unit tests for filtering and persistence.
- Modify `app/config.py`: expose the managed Cookie path under `data_dir`.
- Modify `app/main.py`: select the effective Cookie source and add local settings endpoints.
- Modify `tests/test_config.py`: verify the managed path.
- Modify `tests/test_api.py`: verify status/import/delete, precedence, leakage prevention, and page controls.
- Modify `app/templates/index.html`: Cookie status, import, replacement, and delete controls.
- Modify `app/static/app.js`: error-code-aware import flow and automatic retry.
- Modify `app/static/styles.css`: compact settings/error actions consistent with the current UI.
- Modify `README.md`: setup, privacy, expiration, replacement, and troubleshooting instructions.

### Task 1: Filter and persist Douyin cookies

**Files:**
- Create: `app/douyin_cookies.py`
- Create: `tests/test_douyin_cookies.py`

- [ ] **Step 1: Write failing parser and storage tests**

```python
from pathlib import Path

import pytest

from app.douyin_cookies import CookieFileError, DouyinCookieStore


def cookie_file(*rows: str) -> bytes:
    return ("# Netscape HTTP Cookie File\n" + "\n".join(rows) + "\n").encode()


def test_replace_keeps_only_douyin_domains(tmp_path: Path):
    store = DouyinCookieStore(tmp_path / "auth" / "douyin-cookies.txt")
    store.replace(cookie_file(
        ".douyin.com\tTRUE\t/\tTRUE\t0\tttwid\tdouyin-value",
        ".example.com\tTRUE\t/\tTRUE\t0\tsession\tsecret",
        "#HttpOnly_.www.douyin.com\tTRUE\t/\tTRUE\t0\tsid_guard\tguard-value",
    ))

    saved = store.path.read_text(encoding="utf-8")
    assert "douyin-value" in saved
    assert "guard-value" in saved
    assert "example.com" not in saved
    assert "secret" not in saved
    assert store.configured is True


@pytest.mark.parametrize("payload", [b"", b"not netscape", cookie_file(
    ".example.com\tTRUE\t/\tTRUE\t0\tsession\tsecret"
)])
def test_replace_rejects_invalid_or_non_douyin_files(tmp_path: Path, payload: bytes):
    store = DouyinCookieStore(tmp_path / "auth" / "douyin-cookies.txt")
    with pytest.raises(CookieFileError):
        store.replace(payload)
    assert not store.path.exists()


def test_replace_rejects_files_over_one_mib(tmp_path: Path):
    store = DouyinCookieStore(tmp_path / "auth" / "douyin-cookies.txt")
    with pytest.raises(CookieFileError) as raised:
        store.replace(b"x" * (1024 * 1024 + 1))
    assert raised.value.code == "COOKIE_FILE_TOO_LARGE"


def test_delete_removes_managed_file(tmp_path: Path):
    store = DouyinCookieStore(tmp_path / "auth" / "douyin-cookies.txt")
    store.replace(cookie_file(
        ".douyin.com\tTRUE\t/\tTRUE\t0\tttwid\tvalue"
    ))
    store.delete()
    assert store.configured is False
```

- [ ] **Step 2: Run the tests and verify RED**

Run:

```powershell
.venv\Scripts\python.exe -m pytest tests/test_douyin_cookies.py -q
```

Expected: collection fails with `ModuleNotFoundError: No module named 'app.douyin_cookies'`.

- [ ] **Step 3: Implement the minimal store**

```python
# app/douyin_cookies.py
from pathlib import Path
import os


MAX_COOKIE_BYTES = 1024 * 1024
HEADER = "# Netscape HTTP Cookie File\n"


class CookieFileError(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def _douyin_domain(field: str) -> bool:
    domain = field.removeprefix("#HttpOnly_").lower().lstrip(".")
    return domain == "douyin.com" or domain.endswith(".douyin.com")


def filter_douyin_cookies(payload: bytes) -> str:
    if len(payload) > MAX_COOKIE_BYTES:
        raise CookieFileError("COOKIE_FILE_TOO_LARGE", "Cookie 文件不能超过 1 MiB")
    try:
        text = payload.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise CookieFileError("INVALID_COOKIE_FILE", "需要 Netscape 格式的 cookies.txt") from exc
    if "Netscape HTTP Cookie File" not in text:
        raise CookieFileError("INVALID_COOKIE_FILE", "需要 Netscape 格式的 cookies.txt")

    rows = []
    for line in text.splitlines():
        if not line or (line.startswith("#") and not line.startswith("#HttpOnly_")):
            continue
        fields = line.split("\t")
        if len(fields) == 7 and _douyin_domain(fields[0]):
            rows.append("\t".join(fields))
    if not rows:
        raise CookieFileError("NO_DOUYIN_COOKIES", "文件中没有抖音域 Cookie")
    return HEADER + "\n".join(rows) + "\n"


class DouyinCookieStore:
    def __init__(self, path: Path):
        self.path = path

    @property
    def configured(self) -> bool:
        return self.path.is_file()

    def replace(self, payload: bytes) -> None:
        filtered = filter_douyin_cookies(payload)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(filtered, encoding="utf-8", newline="\n")
        os.chmod(temporary, 0o600)
        temporary.replace(self.path)

    def delete(self) -> None:
        self.path.unlink(missing_ok=True)
```

- [ ] **Step 4: Run the focused tests and verify GREEN**

Run: `.venv\Scripts\python.exe -m pytest tests/test_douyin_cookies.py -q`

Expected: `6 passed`.

- [ ] **Step 5: Commit**

```powershell
git add app/douyin_cookies.py tests/test_douyin_cookies.py
git commit -m "feat: store filtered douyin cookies locally"
```

### Task 2: Select the effective Cookie source

**Files:**
- Modify: `app/config.py`
- Modify: `app/main.py`
- Modify: `tests/test_config.py`
- Modify: `tests/test_api.py`

- [ ] **Step 1: Write failing path and startup tests**

```python
# tests/test_config.py
def test_settings_managed_douyin_cookie_path(tmp_path: Path):
    settings = Settings(data_dir=tmp_path)
    assert settings.managed_douyin_cookies_file == (
        tmp_path / "auth" / "douyin-cookies.txt"
    )


# tests/test_api.py
def test_existing_managed_cookie_is_used_at_startup(tmp_path: Path):
    managed = tmp_path / "auth" / "douyin-cookies.txt"
    managed.parent.mkdir(parents=True)
    managed.write_text("# Netscape HTTP Cookie File\n", encoding="utf-8")
    app = create_app(Settings(data_dir=tmp_path), run_jobs_inline=True)
    assert app.state.runner.extractor.cookie_file == managed


def test_explicit_cookie_file_takes_precedence(tmp_path: Path):
    managed = tmp_path / "auth" / "douyin-cookies.txt"
    managed.parent.mkdir(parents=True)
    managed.write_text("managed", encoding="utf-8")
    explicit = tmp_path / "explicit.txt"
    explicit.write_text("explicit", encoding="utf-8")
    app = create_app(
        Settings(data_dir=tmp_path, cookies_file=explicit),
        run_jobs_inline=True,
    )
    assert app.state.runner.extractor.cookie_file == explicit
```

- [ ] **Step 2: Run the tests and verify RED**

Run:

```powershell
.venv\Scripts\python.exe -m pytest tests/test_config.py::test_settings_managed_douyin_cookie_path tests/test_api.py::test_existing_managed_cookie_is_used_at_startup tests/test_api.py::test_explicit_cookie_file_takes_precedence -q
```

Expected: FAIL because `managed_douyin_cookies_file` does not exist and startup ignores the managed file.

- [ ] **Step 3: Implement path selection**

Add to `Settings`:

```python
@property
def managed_douyin_cookies_file(self) -> Path:
    return self.data_dir / "auth" / "douyin-cookies.txt"
```

In `create_app`, replace direct extractor construction before `app = FastAPI(...)` with:

```python
cookie_store = DouyinCookieStore(settings.managed_douyin_cookies_file)
effective_cookie_file = settings.cookies_file
if effective_cookie_file is None and cookie_store.configured:
    effective_cookie_file = cookie_store.path
extractor = YtDlpExtractor(ffmpeg_path, effective_cookie_file)
```

Immediately after `app = FastAPI(...)`, assign the already-created objects:

```python
app.state.cookie_store = cookie_store
app.state.explicit_cookie_file = settings.cookies_file
```

- [ ] **Step 4: Run focused tests and verify GREEN**

Run the command from Step 2.

Expected: `3 passed`.

- [ ] **Step 5: Commit**

```powershell
git add app/config.py app/main.py tests/test_config.py tests/test_api.py
git commit -m "feat: load managed douyin cookies on startup"
```

### Task 3: Add local Cookie management APIs

**Files:**
- Modify: `app/main.py`
- Modify: `tests/test_api.py`

- [ ] **Step 1: Write failing API tests**

```python
DOUYIN_COOKIE_BYTES = (
    "# Netscape HTTP Cookie File\n"
    ".douyin.com\tTRUE\t/\tTRUE\t0\tttwid\tvalue\n"
    ".example.com\tTRUE\t/\tTRUE\t0\tsession\tsecret\n"
).encode()


def test_cookie_status_import_and_delete(tmp_path: Path):
    app = create_app(Settings(data_dir=tmp_path), run_jobs_inline=True)
    with TestClient(app) as client:
        assert client.get("/api/settings/douyin-cookies").json() == {"configured": False}
        imported = client.post(
            "/api/settings/douyin-cookies",
            files={"file": ("cookies.txt", DOUYIN_COOKIE_BYTES, "text/plain")},
        )
        assert imported.status_code == 200
        assert imported.json() == {"configured": True}
        assert app.state.runner.extractor.cookie_file == app.state.cookie_store.path
        saved = app.state.cookie_store.path.read_text(encoding="utf-8")
        assert "douyin.com" in saved
        assert "example.com" not in saved
        assert "secret" not in saved

        deleted = client.delete("/api/settings/douyin-cookies")
        assert deleted.status_code == 204
        assert app.state.runner.extractor.cookie_file is None
        assert not app.state.cookie_store.path.exists()


def test_cookie_import_maps_validation_errors_without_echoing_content(tmp_path: Path):
    app = create_app(Settings(data_dir=tmp_path), run_jobs_inline=True)
    secret = b"private-cookie-value"
    with TestClient(app) as client:
        response = client.post(
            "/api/settings/douyin-cookies",
            files={"file": ("cookies.txt", secret, "text/plain")},
        )
    assert response.status_code == 422
    assert "private-cookie-value" not in response.text


def test_cookie_import_rejects_payload_over_one_mib(tmp_path: Path):
    app = create_app(Settings(data_dir=tmp_path), run_jobs_inline=True)
    with TestClient(app) as client:
        response = client.post(
            "/api/settings/douyin-cookies",
            files={"file": ("cookies.txt", b"x" * (1024 * 1024 + 1), "text/plain")},
        )
    assert response.status_code == 413


def test_explicit_cookie_configuration_cannot_be_replaced_or_deleted(tmp_path: Path):
    explicit = tmp_path / "explicit.txt"
    explicit.write_text("external", encoding="utf-8")
    app = create_app(
        Settings(data_dir=tmp_path, cookies_file=explicit),
        run_jobs_inline=True,
    )
    with TestClient(app) as client:
        imported = client.post(
            "/api/settings/douyin-cookies",
            files={"file": ("cookies.txt", DOUYIN_COOKIE_BYTES, "text/plain")},
        )
        deleted = client.delete("/api/settings/douyin-cookies")
    assert imported.status_code == 409
    assert deleted.status_code == 409
    assert explicit.read_text(encoding="utf-8") == "external"
```

- [ ] **Step 2: Run API tests and verify RED**

Run:

```powershell
.venv\Scripts\python.exe -m pytest tests/test_api.py -k "cookie_status or cookie_import or explicit_cookie_configuration" -q
```

Expected: FAIL with 404 responses because the endpoints do not exist.

- [ ] **Step 3: Implement the endpoints**

Add the exact import:

```python
from app.douyin_cookies import CookieFileError, MAX_COOKIE_BYTES
```

Then add:

```python
@app.get("/api/settings/douyin-cookies")
async def douyin_cookie_status():
    return {
        "configured": bool(
            settings.cookies_file or app.state.cookie_store.configured
        )
    }

def reject_explicit_cookie_management() -> None:
    if settings.cookies_file is not None:
        raise HTTPException(
            status_code=409,
            detail="Cookie 由 APP_COOKIES_FILE 管理，请在启动配置中修改",
        )

@app.post("/api/settings/douyin-cookies")
async def import_douyin_cookies(file: UploadFile):
    reject_explicit_cookie_management()
    payload = await file.read(MAX_COOKIE_BYTES + 1)
    await file.close()
    try:
        app.state.cookie_store.replace(payload)
    except CookieFileError as exc:
        status = 413 if exc.code == "COOKIE_FILE_TOO_LARGE" else 422
        raise HTTPException(status_code=status, detail=str(exc)) from exc
    app.state.runner.extractor.cookie_file = app.state.cookie_store.path
    return {"configured": True}

@app.delete("/api/settings/douyin-cookies", status_code=204)
async def delete_douyin_cookies():
    reject_explicit_cookie_management()
    app.state.cookie_store.delete()
    app.state.runner.extractor.cookie_file = None
    return Response(status_code=204)
```

- [ ] **Step 4: Run focused and extractor tests**

Run:

```powershell
.venv\Scripts\python.exe -m pytest tests/test_api.py tests/test_extractor.py -q
```

Expected: all tests pass, including the existing probe/download/audio `cookiefile` behavior.

- [ ] **Step 5: Commit**

```powershell
git add app/main.py tests/test_api.py
git commit -m "feat: add local douyin cookie management api"
```

### Task 4: Add the consent-driven browser UI

**Files:**
- Modify: `app/templates/index.html`
- Modify: `app/static/app.js`
- Modify: `app/static/styles.css`
- Modify: `tests/test_api.py`

- [ ] **Step 1: Extend the homepage contract test**

Add these assertions to `test_homepage_contains_tool_controls`:

```python
assert 'id="cookie-status"' in response.text
assert 'id="cookie-import"' in response.text
assert 'id="cookie-file"' in response.text
assert 'id="cookie-delete"' in response.text
assert 'id="cookie-error-actions"' in response.text
assert "Cookie 仅保存在本机" in response.text
```

Add a static JavaScript contract test:

```python
def test_frontend_handles_login_required_cookie_retry(tmp_path: Path):
    app = create_app(Settings(data_dir=tmp_path), run_jobs_inline=True)
    with TestClient(app) as client:
        script = client.get("/static/app.js").text
    assert 'job.error_code === "LOGIN_REQUIRED"' in script
    assert 'fetch("/api/settings/douyin-cookies"' in script
    assert "await startParse()" in script
```

- [ ] **Step 2: Run the contract tests and verify RED**

Run:

```powershell
.venv\Scripts\python.exe -m pytest tests/test_api.py -k "homepage_contains or frontend_handles" -q
```

Expected: FAIL because the controls and JavaScript flow do not exist.

- [ ] **Step 3: Add accessible Cookie controls**

Add a compact row below `.upload-row`:

```html
<div class="cookie-settings" aria-label="抖音访问授权">
  <div>
    <strong>抖音 Cookie</strong>
    <span id="cookie-status">正在检查</span>
    <small>Cookie 仅保存在本机，可随时删除</small>
  </div>
  <div class="cookie-settings-actions">
    <button id="cookie-import" class="secondary-button" type="button">导入</button>
    <button id="cookie-delete" class="danger-button" type="button" hidden>删除</button>
    <input id="cookie-file" type="file" accept=".txt,text/plain" hidden>
  </div>
</div>
```

Inside `#error-panel`, add:

```html
<div id="cookie-error-actions" class="cookie-error-actions" hidden>
  <span>抖音近期可能要求有效 Cookie。</span>
  <button id="cookie-error-import" class="secondary-button" type="button">导入 Cookie 并重试</button>
</div>
```

- [ ] **Step 4: Implement error-code-aware import and retry**

In `app.js`, cache the new controls and retry intent:

```javascript
const errorText = document.querySelector("#error-text");
const cookieStatus = document.querySelector("#cookie-status");
const cookieImport = document.querySelector("#cookie-import");
const cookieDelete = document.querySelector("#cookie-delete");
const cookieFile = document.querySelector("#cookie-file");
const cookieErrorActions = document.querySelector("#cookie-error-actions");
const cookieErrorImport = document.querySelector("#cookie-error-import");
let retryAfterCookieImport = false;
```

Extract the current parse listener body into this complete function, preserving `sourceInput.value` as the retry source:

```javascript
async function startParse() {
  const inputText = sourceInput.value.trim();
  if (!inputText) return showError("请粘贴视频链接或分享文案");
  setBusy(true);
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
}

parseButton.addEventListener("click", startParse);
```

Remove the old inline parse listener. Change failed-job handling to:

```javascript
if (job.status === "failed") {
  return showError(
    job.error_message || "解析失败",
    job.error_code === "LOGIN_REQUIRED",
  );
}
```

Use these focused functions:

```javascript
function showError(message, offerCookieImport = false) {
  statusPanel.hidden = true;
  resultPanel.hidden = true;
  errorPanel.hidden = false;
  errorText.textContent = message;
  cookieErrorActions.hidden = !offerCookieImport;
  setBusy(false);
}

async function loadCookieStatus() {
  try {
    const response = await fetch("/api/settings/douyin-cookies");
    if (!response.ok) return;
    const state = await response.json();
    cookieStatus.textContent = state.configured ? "已配置" : "未配置";
    cookieDelete.hidden = !state.configured;
  } catch (_error) {
    cookieStatus.textContent = "状态读取失败";
  }
}

async function importCookies(file, retry) {
  const body = new FormData();
  body.append("file", file);
  const response = await fetch("/api/settings/douyin-cookies", {
    method: "POST",
    body,
  });
  const payload = await response.json();
  if (!response.ok) return showError(payload.detail || "Cookie 导入失败", true);
  await loadCookieStatus();
  if (retry) await startParse();
}
```

Wire both import buttons to the same hidden file input and implement deletion exactly as follows:

```javascript
cookieImport.addEventListener("click", () => {
  retryAfterCookieImport = false;
  cookieFile.click();
});

cookieErrorImport.addEventListener("click", () => {
  retryAfterCookieImport = true;
  cookieFile.click();
});

cookieFile.addEventListener("change", async () => {
  const file = cookieFile.files[0];
  const retry = retryAfterCookieImport;
  retryAfterCookieImport = false;
  cookieFile.value = "";
  if (file) await importCookies(file, retry);
});

cookieDelete.addEventListener("click", async () => {
  if (!window.confirm("确定删除本机保存的抖音 Cookie 吗？")) return;
  const response = await fetch("/api/settings/douyin-cookies", {method: "DELETE"});
  if (!response.ok) {
    const payload = await response.json();
    return showError(payload.detail || "Cookie 删除失败");
  }
  await loadCookieStatus();
});

loadCookieStatus();
loadHistory();
```

Replace the previous final `loadHistory();` call so each startup function is called once.

- [ ] **Step 5: Add restrained responsive styles**

Add unframed row styles using the existing borders/colors:

```css
.cookie-settings,
.cookie-settings-actions,
.cookie-error-actions {
  display: flex;
  align-items: center;
  gap: 12px;
}

.cookie-settings {
  justify-content: space-between;
  padding-top: 18px;
  border-top: 1px solid #dfe5e1;
}

.cookie-settings small {
  display: block;
  margin-top: 4px;
  color: #68736d;
}

.cookie-error-actions {
  margin-top: 12px;
  flex-wrap: wrap;
}

@media (max-width: 640px) {
  .cookie-settings {
    align-items: flex-start;
    flex-direction: column;
  }
}
```

- [ ] **Step 6: Run contract and full API tests**

Run: `.venv\Scripts\python.exe -m pytest tests/test_api.py -q`

Expected: all API and homepage contract tests pass.

- [ ] **Step 7: Commit**

```powershell
git add app/templates/index.html app/static/app.js app/static/styles.css tests/test_api.py
git commit -m "feat: add douyin cookie import controls"
```

### Task 5: Document, verify, and perform the authorized live check

**Files:**
- Modify: `README.md`
- Modify: `.gitignore`
- Test: all `tests/`

- [ ] **Step 1: Add a failing repository-safety test**

In `tests/test_packaging.py`, add:

```python
def test_cookie_files_are_ignored():
    ignore = Path(".gitignore").read_text(encoding="utf-8")
    assert "cookies.txt" in ignore
    assert "*-cookies.txt" in ignore
```

- [ ] **Step 2: Run it and verify RED**

Run: `.venv\Scripts\python.exe -m pytest tests/test_packaging.py::test_cookie_files_are_ignored -q`

Expected: FAIL because the patterns are absent.

- [ ] **Step 3: Update safety patterns and user documentation**

Add to `.gitignore`:

```gitignore
cookies.txt
*-cookies.txt
```

Update README sections “第一次使用”, “数据、隐私和配置”, and “为什么解析失败” with these facts:

```markdown
如果抖音提示需要访问授权，请只导出抖音域的 Netscape `cookies.txt`，在错误区域点击“导入 Cookie 并重试”。VIDPARSE 会过滤掉其他域名，只把抖音 Cookie 保存到本机数据目录。Cookie 会过期；再次失败时请重新导出并替换。Cookie 属于敏感凭据，不要发送给他人或提交到 Git。
```

- [ ] **Step 4: Run formatting checks and the complete offline suite**

Run:

```powershell
git diff --check
.venv\Scripts\python.exe -m pytest -m "not live" -q
```

Expected: no whitespace errors and all tests pass.

- [ ] **Step 5: Start the local server and verify the UI with Playwright**

Run the app on an unused loopback port, then verify desktop (`1440x900`) and mobile (`390x844`): Cookie controls do not overlap, the file input is hidden, `LOGIN_REQUIRED` reveals the error action, import updates status, and delete restores “未配置”. Capture screenshots under `output/playwright/`; do not capture Cookie contents.

- [ ] **Step 6: Perform the authorized live metadata check**

Use the user-provided Cookie file through the new local API, then parse `https://v.douyin.com/UjTfXZXY1W8/`. Verify the job reaches `ready` and title contains `爆款口播万能公式`. Do not print, log, copy into the repository, or commit Cookie contents. Delete the managed Cookie after the check only if the user asks; otherwise leave it configured for their local VIDPARSE installation.

- [ ] **Step 7: Build and smoke-test the Windows desktop package**

Run:

```powershell
.venv\Scripts\python.exe scripts\build_desktop.py
```

Start `dist\VIDPARSE\VIDPARSE.exe`, verify `/health` returns HTTP 200, open the Cookie import flow, and confirm the process releases its port on exit. macOS remains CI-built and pre-release until true-device verification.

- [ ] **Step 8: Commit**

```powershell
git add .gitignore README.md tests/test_packaging.py
git commit -m "docs: explain douyin cookie authorization"
```

### Task 6: Final review and release readiness

**Files:**
- Review only: all files changed by Tasks 1-5

- [ ] **Step 1: Review the change against the design**

Confirm every design requirement has evidence: anonymous-first behavior, explicit import, Douyin-only filtering, local persistence, status/replacement/deletion, environment precedence, non-leaking errors, automatic retry, Windows package smoke test, and macOS pre-release caveat.

- [ ] **Step 2: Run final verification from a clean process**

Run:

```powershell
git status --short
git diff HEAD~5 --check
.venv\Scripts\python.exe -m pytest -m "not live" -q
```

Expected: only intentional changes are present, no whitespace errors, and the complete offline suite passes.

- [ ] **Step 3: Request code review before publishing**

Invoke `superpowers:requesting-code-review`, address any high-confidence correctness or security findings, rerun the affected tests, and only then rebuild the release archive.
