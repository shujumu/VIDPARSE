# VIDPARSE Cross-Platform Desktop and Open-Source Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 将现有本地 FastAPI 工具发布为可从源码运行、也可下载 Windows 10/11 与 macOS 桌面包运行的开源项目。

**Architecture:** 保留现有 Web 后端和界面，新增独立 `app.desktop` 启动器：选择空闲本机端口、在线程中运行 Uvicorn、等待健康检查、用 pywebview 加载本地页面，并在窗口关闭时停止服务。配置集中使用跨平台用户数据目录；PyInstaller 分平台构建应用，FFmpeg 通过桌面构建依赖进入发布包而不进入 Git。

**Tech Stack:** Python 3.11+、FastAPI、Uvicorn、pywebview、PyInstaller、imageio-ffmpeg、pytest、GitHub Actions

---

## 文件结构

- `app/platform_paths.py`：唯一负责解析 Windows/macOS/Linux 用户数据目录。
- `app/desktop.py`：唯一负责桌面生命周期、端口选择、服务启动和窗口关闭。
- `app/config.py`：读取环境变量并组合平台默认路径、FFmpeg 路径。
- `app/main.py`：提供现有 API 和 `/health`，不包含桌面窗口逻辑。
- `packaging/vidparse.spec`：PyInstaller 资源和入口配置。
- `scripts/build_desktop.py`：调用 PyInstaller，并在当前平台生成可发布产物。
- `assets/vidparse.png`、`assets/vidparse.ico`：唯一正式品牌资源；macOS 构建时由 PNG 生成 ICNS。
- `.github/workflows/test.yml`：Windows/macOS 离线测试。
- `.github/workflows/build-desktop.yml`：手动触发双平台构建并上传 artifact。

### Task 1: 跨平台用户数据目录

**Files:**
- Create: `app/platform_paths.py`
- Create: `tests/test_platform_paths.py`
- Modify: `app/config.py`
- Modify: `tests/test_config.py`

- [ ] **Step 1: 写失败测试**

```python
def test_windows_data_dir_uses_local_app_data(monkeypatch, tmp_path):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    assert default_data_dir("win32") == tmp_path / "VIDPARSE"

def test_macos_data_dir_uses_application_support(monkeypatch, tmp_path):
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    assert default_data_dir("darwin") == tmp_path / "Library" / "Application Support" / "VIDPARSE"

def test_settings_model_dir_defaults_under_data_dir(monkeypatch, tmp_path):
    monkeypatch.setenv("APP_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("APP_WHISPER_MODEL_DIR", raising=False)
    settings = Settings.from_env()
    assert settings.whisper_model_dir == tmp_path / "models"
```

- [ ] **Step 2: 运行测试并确认失败**

Run: `.venv\Scripts\python.exe -m pytest tests/test_platform_paths.py tests/test_config.py -q`

Expected: FAIL，原因是 `default_data_dir` 不存在且模型目录仍为开发者私有路径。

- [ ] **Step 3: 实现最小路径解析**

```python
def default_data_dir(platform: str = sys.platform) -> Path:
    if platform == "win32":
        root = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
        return root / "VIDPARSE"
    if platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "VIDPARSE"
    return Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")) / "vidparse"
```

`Settings.from_env()` 先解析 `APP_DATA_DIR`，再把默认模型目录设为 `<data_dir>/models`。删除 `D:\AI_Models\faster-whisper` 默认值。

- [ ] **Step 4: 验证测试和完整回归**

Run: `.venv\Scripts\python.exe -m pytest tests/test_platform_paths.py tests/test_config.py -q`

Expected: PASS。

Run: `.venv\Scripts\python.exe -m pytest -m "not live" -q`

Expected: 现有测试与新增测试全部 PASS。

- [ ] **Step 5: 提交**

```powershell
git add app/platform_paths.py app/config.py tests/test_platform_paths.py tests/test_config.py
git commit -m "feat: use platform application data directories"
```

### Task 2: 健康检查和可诊断配置

**Files:**
- Modify: `app/main.py`
- Modify: `app/config.py`
- Modify: `tests/test_api.py`
- Modify: `tests/test_config.py`

- [ ] **Step 1: 写失败测试**

```python
def test_health_reports_runtime_capabilities(tmp_path):
    app = create_app(Settings(data_dir=tmp_path), run_jobs_inline=True)
    with TestClient(app) as client:
        response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert isinstance(response.json()["ffmpeg_available"], bool)

def test_server_defaults_to_loopback(monkeypatch):
    monkeypatch.delenv("APP_HOST", raising=False)
    monkeypatch.delenv("APP_PORT", raising=False)
    settings = Settings.from_env()
    assert settings.host == "127.0.0.1"
    assert settings.port == 8001
```

- [ ] **Step 2: 运行并确认失败**

Run: `.venv\Scripts\python.exe -m pytest tests/test_api.py::test_health_reports_runtime_capabilities tests/test_config.py::test_server_defaults_to_loopback -q`

Expected: FAIL，缺少端点和配置字段。

- [ ] **Step 3: 增加配置与健康端点**

`Settings` 增加 `host: str = "127.0.0.1"`、`port: int = 8001`，从 `APP_HOST`、`APP_PORT` 读取。新增：

```python
@app.get("/health")
async def health():
    return {
        "status": "ok",
        "ffmpeg_available": app.state.ffmpeg_available,
        "transcription_available": transcriber.is_available(),
    }
```

`WhisperTranscriber.is_available()` 只检查依赖能否导入，不加载模型。

- [ ] **Step 4: 验证**

Run: `.venv\Scripts\python.exe -m pytest tests/test_api.py tests/test_config.py tests/test_transcription.py -q`

Expected: PASS。

- [ ] **Step 5: 提交**

```powershell
git add app/main.py app/config.py app/transcription.py tests/test_api.py tests/test_config.py tests/test_transcription.py
git commit -m "feat: add local runtime health check"
```

### Task 3: 桌面启动器生命周期

**Files:**
- Create: `app/desktop.py`
- Create: `tests/test_desktop.py`
- Modify: `pyproject.toml`

- [ ] **Step 1: 写失败测试**

```python
def test_find_free_port_returns_bindable_loopback_port():
    port = find_free_port()
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", port))

def test_desktop_stops_server_when_window_closes(fake_webview, fake_server):
    run_desktop(webview_module=fake_webview, server_factory=lambda *_: fake_server)
    assert fake_webview.created_url.startswith("http://127.0.0.1:")
    assert fake_server.started
    assert fake_server.stopped
```

- [ ] **Step 2: 运行并确认失败**

Run: `.venv\Scripts\python.exe -m pytest tests/test_desktop.py -q`

Expected: FAIL，`app.desktop` 不存在。

- [ ] **Step 3: 实现桌面启动器**

实现以下职责，不复制 API 代码：

```python
def find_free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])

def run_desktop(webview_module=webview, server_factory=DesktopServer) -> None:
    port = find_free_port()
    server = server_factory(create_app(), "127.0.0.1", port)
    server.start_and_wait(f"http://127.0.0.1:{port}/health")
    webview_module.create_window("VIDPARSE", f"http://127.0.0.1:{port}", width=1180, height=780, min_size=(900, 640))
    try:
        webview_module.start()
    finally:
        server.stop()
```

桌面 extras：

```toml
desktop = [
  "pywebview>=5.4,<7",
  "pyinstaller>=6.12,<7",
  "imageio-ffmpeg>=0.6,<1",
]
```

并增加脚本入口：`vidparse-desktop = "app.desktop:main"`。

- [ ] **Step 4: 验证生命周期测试**

Run: `.venv\Scripts\python.exe -m pytest tests/test_desktop.py -q`

Expected: PASS，测试不创建真实 GUI。

- [ ] **Step 5: 提交**

```powershell
git add app/desktop.py tests/test_desktop.py pyproject.toml
git commit -m "feat: add pywebview desktop launcher"
```

### Task 4: FFmpeg 与桌面资源发现

**Files:**
- Modify: `app/config.py`
- Modify: `tests/test_config.py`
- Create: `assets/vidparse.png`
- Create: `assets/vidparse.ico`
- Modify: `.gitignore`

- [ ] **Step 1: 写失败测试**

```python
def test_find_ffmpeg_uses_packaged_binary(monkeypatch, tmp_path):
    binary = tmp_path / "ffmpeg.exe"
    binary.write_bytes(b"")
    monkeypatch.setattr(config, "packaged_ffmpeg", lambda: binary)
    assert find_ffmpeg(None) == str(binary)
```

- [ ] **Step 2: 运行并确认失败**

Run: `.venv\Scripts\python.exe -m pytest tests/test_config.py::test_find_ffmpeg_uses_packaged_binary -q`

Expected: FAIL，`packaged_ffmpeg` 不存在。

- [ ] **Step 3: 实现发现顺序并整理图标**

发现顺序固定为：`APP_FFMPEG_PATH`、PyInstaller 打包目录、`imageio_ffmpeg.get_ffmpeg_exe()`、系统 `PATH`。任何探测异常都继续下一项，不阻止应用基础功能启动。

把用户确认的图 2 保存为 `assets/vidparse.png`，生成 `assets/vidparse.ico`；删除根目录重复 ICO，并在 `.gitignore` 增加 `*.lnk`、`*.log`、`dist/`、`build/`、`*.spec.bak`。

- [ ] **Step 4: 验证**

Run: `.venv\Scripts\python.exe -m pytest tests/test_config.py -q`

Expected: PASS。

Run: `git status --short --ignored`

Expected: 数据、日志、虚拟环境和构建产物均 ignored；仅正式图标处于待提交状态。

- [ ] **Step 5: 提交**

```powershell
git add app/config.py tests/test_config.py assets/vidparse.png assets/vidparse.ico .gitignore
git commit -m "feat: package desktop media dependencies"
```

### Task 5: PyInstaller 双平台构建

**Files:**
- Create: `packaging/vidparse.spec`
- Create: `scripts/build_desktop.py`
- Create: `tests/test_packaging.py`

- [ ] **Step 1: 写失败测试**

```python
def test_spec_includes_frontend_and_brand_assets():
    text = Path("packaging/vidparse.spec").read_text(encoding="utf-8")
    assert "app/templates" in text
    assert "app/static" in text
    assert "assets/vidparse" in text
    assert "app.desktop" in text
```

- [ ] **Step 2: 运行并确认失败**

Run: `.venv\Scripts\python.exe -m pytest tests/test_packaging.py -q`

Expected: FAIL，spec 不存在。

- [ ] **Step 3: 创建构建配置**

spec 使用 `app/desktop.py` 入口，收集 `app/templates`、`app/static`、pywebview、imageio-ffmpeg 二进制和正式图标；Windows 配置 `console=False` 与 ICO，macOS 配置 `.app` 与构建阶段生成的 ICNS。`scripts/build_desktop.py` 清理当前平台的临时 `build/`，调用：

```python
subprocess.run(
    [sys.executable, "-m", "PyInstaller", "--noconfirm", "packaging/vidparse.spec"],
    check=True,
)
```

只生成当前平台产物，不尝试跨平台编译。

- [ ] **Step 4: 验证配置和 Windows 构建**

Run: `.venv\Scripts\python.exe -m pytest tests/test_packaging.py -q`

Expected: PASS。

Run: `.venv\Scripts\python.exe scripts/build_desktop.py`

Expected on Windows: `dist/VIDPARSE/VIDPARSE.exe` 存在，退出码 0。

- [ ] **Step 5: 提交**

```powershell
git add packaging/vidparse.spec scripts/build_desktop.py tests/test_packaging.py
git commit -m "build: add cross-platform desktop packaging"
```

### Task 6: 开源基础文件与使用文档

**Files:**
- Create: `LICENSE`
- Create: `CONTRIBUTING.md`
- Create: `SECURITY.md`
- Create: `CHANGELOG.md`
- Create: `.env.example`
- Rewrite: `README.md`
- Modify: `run.ps1`

- [ ] **Step 1: 写文档验收测试**

```python
def test_open_source_files_are_complete():
    required = ["LICENSE", "CONTRIBUTING.md", "SECURITY.md", "CHANGELOG.md", ".env.example"]
    assert all(Path(name).is_file() for name in required)
    readme = Path("README.md").read_text(encoding="utf-8")
    for phrase in ["Windows 10/11", "macOS", "FFmpeg", "未签名", "APP_DATA_DIR", "MIT"]:
        assert phrase in readme
```

- [ ] **Step 2: 运行并确认失败**

Run: `.venv\Scripts\python.exe -m pytest tests/test_packaging.py::test_open_source_files_are_complete -q`

Expected: FAIL，基础文件缺失。

- [ ] **Step 3: 补齐开源文件**

使用 MIT License。README 包含：截图、功能边界、Release 下载、Windows/macOS 首次启动、源码安装、桌面开发模式、FFmpeg、转写依赖、数据目录、配置表、测试、常见错误、隐私与内容授权说明。`SECURITY.md` 指导通过 GitHub Security Advisory 私下报告漏洞，不要求填写私人邮箱。`.env.example` 只包含非敏感示例和值为空的 Cookie 路径。

`run.ps1` 使用 `Settings` 的 host/port，保持浏览器开发模式；确保文件只含 ASCII 或保存为 Windows PowerShell 5.1 可读的带 BOM UTF-8。

- [ ] **Step 4: 验证文档与源码运行**

Run: `.venv\Scripts\python.exe -m pytest tests/test_packaging.py::test_open_source_files_are_complete -q`

Expected: PASS。

Run: `powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\run.ps1`

Expected: `/health` 返回 200，关闭进程后端口释放。

- [ ] **Step 5: 提交**

```powershell
git add LICENSE CONTRIBUTING.md SECURITY.md CHANGELOG.md .env.example README.md run.ps1 tests/test_packaging.py
git commit -m "docs: prepare repository for open source users"
```

### Task 7: Windows/macOS CI 与桌面构建产物

**Files:**
- Create: `.github/workflows/test.yml`
- Create: `.github/workflows/build-desktop.yml`

- [ ] **Step 1: 写静态工作流测试**

```python
def test_ci_covers_windows_and_macos():
    text = Path(".github/workflows/test.yml").read_text(encoding="utf-8")
    assert "windows-latest" in text
    assert "macos-latest" in text
    assert 'pytest -m "not live"' in text
```

- [ ] **Step 2: 运行并确认失败**

Run: `.venv\Scripts\python.exe -m pytest tests/test_packaging.py::test_ci_covers_windows_and_macos -q`

Expected: FAIL，工作流不存在。

- [ ] **Step 3: 创建工作流**

`test.yml` 在 push/PR 上使用 Windows/macOS 矩阵、Python 3.11，安装 `.[dev]` 并运行离线测试。`build-desktop.yml` 仅 `workflow_dispatch`，矩阵安装 `.[dev,desktop]`、运行测试、运行构建脚本，再分别上传 Windows ZIP 和 macOS ZIP artifact；不自动创建 Release，不使用签名密钥。

- [ ] **Step 4: 验证 YAML 与测试**

Run: `.venv\Scripts\python.exe -m pytest tests/test_packaging.py -q`

Expected: PASS。

Run: `.venv\Scripts\python.exe -c "import yaml; [yaml.safe_load(open(p, encoding='utf-8')) for p in ['.github/workflows/test.yml', '.github/workflows/build-desktop.yml']]"`

Expected: 退出码 0；将 `PyYAML` 放入 dev 依赖以支持该检查。

- [ ] **Step 5: 提交**

```powershell
git add .github/workflows/test.yml .github/workflows/build-desktop.yml pyproject.toml tests/test_packaging.py
git commit -m "ci: test and build desktop apps on two platforms"
```

### Task 8: 最终验收与发布清单

**Files:**
- Create: `docs/releasing.md`

- [ ] **Step 1: 完整测试**

Run: `.venv\Scripts\python.exe -m pytest -m "not live" -q`

Expected: 全部 PASS，无错误和未处理警告。

- [ ] **Step 2: Windows 桌面实测**

Run: `.venv\Scripts\python.exe scripts/build_desktop.py`

然后运行 `dist\VIDPARSE\VIDPARSE.exe`，验证窗口出现、首页加载、上传小视频可预览、关闭窗口后无监听端口和残留 VIDPARSE 进程。

- [ ] **Step 3: 干净目录安装测试**

从 `git archive HEAD` 解压到临时目录，创建全新 venv，安装 `.[dev,desktop]`，运行离线测试和桌面启动器。确认源码目录没有生成 `data/`；数据写入 `%LOCALAPPDATA%\VIDPARSE`。

- [ ] **Step 4: 写发布清单**

`docs/releasing.md` 必须包含：更新版本号和 CHANGELOG、触发双平台构建、下载并验证 SHA-256、Windows 10/11 实测、macOS Intel/Apple Silicon 兼容说明、未签名首次打开步骤、上传 GitHub Release、回滚方式。

- [ ] **Step 5: macOS 验收**

在 macOS runner 或真实 macOS 机器下载 artifact，验证 `.app` 启动、数据写入 `~/Library/Application Support/VIDPARSE`、关闭窗口后服务退出。未完成这一步前 Release 标记为预发布。

- [ ] **Step 6: 最终仓库检查并提交**

Run: `git status --short --ignored`

Expected: 未提交列表不包含数据库、媒体、日志、模型、构建目录或凭据。

```powershell
git add docs/releasing.md
git commit -m "docs: add desktop release checklist"
```
