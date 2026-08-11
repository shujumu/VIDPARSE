# 公网 MVP 部署改造实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 让视频解析器在保留本地开发体验的同时，具备部署到 Netlify + Render/Railway 的公网 MVP 基础。

**Architecture:** 前端静态资源部署到 Netlify，FastAPI 后端部署到 Render，继续负责 yt-dlp、FFmpeg 和任务队列；公网数据层通过环境变量切换到 PostgreSQL 和 S3 兼容对象存储，本地仍使用 SQLite 和 `data` 目录。音频下载和平台元数据沿用现有任务流程，语音识别先保留可替换服务边界。

**Tech Stack:** Python 3.11、FastAPI、yt-dlp、FFmpeg、SQLite/PostgreSQL、S3 兼容 SDK、Docker、Netlify、Render/Railway。

---

### Task 1: 公网配置边界

**Files:**
- Modify: `app/config.py`
- Modify: `app/main.py`
- Test: `tests/test_config.py`, `tests/test_api.py`

- [ ] **Step 1: 写失败测试**：覆盖 `APP_DATABASE_URL`、`APP_STORAGE_BACKEND`、`APP_PUBLIC_BASE_URL` 的读取，以及 Cookie 缺失时应用仍可启动。
- [ ] **Step 2: 运行针对性测试确认失败**：`\.venv\Scripts\python.exe -m pytest tests/test_config.py tests/test_api.py -q`，预期新配置断言失败。
- [ ] **Step 3: 实现最小配置扩展**：增加数据库、对象存储、CORS、最大时长和公网 URL 字段；敏感值只从环境变量读取，不写日志。
- [ ] **Step 4: 运行测试确认通过**：同一命令应全部通过。
- [ ] **Step 5: 提交**：`git add app/config.py app/main.py tests/test_config.py tests/test_api.py; git commit -m "feat: add public deployment settings"`。

### Task 2: PostgreSQL/SQLite 数据库适配

**Files:**
- Modify: `app/job_store.py`
- Modify: `app/main.py`
- Modify: `pyproject.toml`
- Test: `tests/test_job_store.py`

- [ ] **Step 1: 写失败测试**：保留 SQLite 测试，并增加数据库工厂在未配置公网 URL 时选择 SQLite 的断言。
- [ ] **Step 2: 运行测试确认失败**：`\.venv\Scripts\python.exe -m pytest tests/test_job_store.py -q`。
- [ ] **Step 3: 实现数据库边界**：抽出最小连接/迁移接口；本地使用现有 SQLite，公网 URL 使用 PostgreSQL 驱动；不改变任务状态和抢占语义。
- [ ] **Step 4: 运行全量离线测试**：`\.venv\Scripts\python.exe -m pytest -m "not live" -q`。
- [ ] **Step 5: 提交**：`git add app/job_store.py app/main.py pyproject.toml tests/test_job_store.py; git commit -m "feat: support production database backend"`。

### Task 3: S3 兼容对象存储

**Files:**
- Create: `app/object_storage.py`
- Modify: `app/storage.py`
- Modify: `app/main.py`
- Modify: `pyproject.toml`
- Test: `tests/test_storage.py`, `tests/test_api.py`

- [ ] **Step 1: 写失败测试**：覆盖本地存储保持现状、S3 存储生成短期下载 URL、缺少密钥时返回明确配置错误。
- [ ] **Step 2: 运行测试确认失败**：`\.venv\Scripts\python.exe -m pytest tests/test_storage.py tests/test_api.py -q`。
- [ ] **Step 3: 实现最小存储接口**：定义上传、生成签名 URL、删除和过期清理四个操作；本地后端继续返回本地文件响应，公网后端返回私有对象的短期 URL。
- [ ] **Step 4: 运行测试确认通过**：同一命令和全量离线测试均通过。
- [ ] **Step 5: 提交**：`git add app/object_storage.py app/storage.py app/main.py pyproject.toml tests/test_storage.py tests/test_api.py; git commit -m "feat: add object storage backend"`。

### Task 4: 音频下载与平台元数据

**Files:**
- Modify: `app/domain.py`
- Modify: `app/extractor.py`
- Modify: `app/task_runner.py`
- Modify: `app/main.py`
- Modify: `app/templates/index.html`
- Modify: `app/static/app.js`
- Modify: `app/static/styles.css`
- Test: `tests/test_extractor.py`, `tests/test_task_runner.py`, `tests/test_api.py`

- [ ] **Step 1: 写失败测试**：覆盖元数据中的简介/标签字段、音频任务状态和音频下载地址。
- [ ] **Step 2: 运行测试确认失败**：`\.venv\Scripts\python.exe -m pytest tests/test_extractor.py tests/test_task_runner.py tests/test_api.py -q`。
- [ ] **Step 3: 实现最小功能**：从 yt-dlp 信息读取简介和标签；增加音频下载任务，使用 FFmpeg 输出 MP3 或 M4A；前端只增加清晰的音频下载入口，不加入 OCR 或编辑器。
- [ ] **Step 4: 运行全量测试和脚本检查**：`\.venv\Scripts\python.exe -m pytest -m "not live" -q`、`node --check app/static/app.js`。
- [ ] **Step 5: 提交**：`git add app tests; git commit -m "feat: add audio download and metadata"`。

### Task 5: Docker 与 Netlify/Render 部署配置

**Files:**
- Create: `Dockerfile`
- Create: `.dockerignore`
- Create: `render.yaml`
- Create: `netlify.toml`
- Create: `frontend/index.html`
- Create: `frontend/app.js`
- Create: `frontend/styles.css`
- Modify: `README.md`

- [ ] **Step 1: 写配置验收脚本**：检查 Dockerfile 包含 FFmpeg、健康检查路径存在、Netlify 构建目录和后端 API 地址变量已声明。
- [ ] **Step 2: 运行脚本确认失败**：`\.venv\Scripts\python.exe -m pytest tests/test_deploy_config.py -q`。
- [ ] **Step 3: 添加最小部署配置**：容器启动 `uvicorn app.main:app`；Render 使用环境变量注入数据库、对象存储和 CORS；将现有模板和静态脚本复制为 `frontend/index.html`、`frontend/app.js`、`frontend/styles.css` 并改用 `PUBLIC_API_BASE_URL`，Netlify 只托管该目录并将 `/api/*` 代理到后端。
- [ ] **Step 4: 本地构建验收**：运行 `docker build -t video-extractor:local .`，再启动容器并请求 `/health`，预期 HTTP 200。
- [ ] **Step 5: 提交**：`git add Dockerfile .dockerignore render.yaml netlify.toml README.md tests/test_deploy_config.py; git commit -m "chore: add public deployment configuration"`。

### Task 6: 公网安全和运维限制

**Files:**
- Modify: `app/main.py`
- Modify: `app/task_runner.py`
- Modify: `app/config.py`
- Test: `tests/test_api.py`, `tests/test_task_runner.py`
- Modify: `README.md`

- [ ] **Step 1: 写失败测试**：覆盖超大上传、过长视频任务、并发上限、任务超时和无 Cookie 抖音错误提示。
- [ ] **Step 2: 运行测试确认失败**：`\.venv\Scripts\python.exe -m pytest tests/test_api.py tests/test_task_runner.py -q`。
- [ ] **Step 3: 实现限制**：在入口校验大小和时长；任务超时后清理临时文件并写入可理解的失败状态；CORS 只允许配置的 Netlify 域名；错误响应不暴露 Cookie 或服务器路径。
- [ ] **Step 4: 运行最终验证**：离线测试、编译、脚本语法、`git diff --check` 和 Docker 健康检查全部通过。
- [ ] **Step 5: 提交**：`git add app tests README.md; git commit -m "feat: harden public MVP limits"`。

### Task 7: 部署前真实验收

**Files:**
- No source changes unless a verified deployment failure requires one.

- [ ] **Step 1: 在本地容器中验证**：使用非敏感测试配置验证健康检查、解析接口、音频任务和过期清理。
- [ ] **Step 2: 部署后端**：在 Render/Railway 配置环境变量、PostgreSQL 和对象存储，确认 `/health` 和 CORS。
- [ ] **Step 3: 部署前端**：Netlify 设置后端 API 地址，确认链接解析、选择画质、视频/音频下载。
- [ ] **Step 4: 记录外部风险**：真实平台验收只使用用户有权处理的公开链接；不输出 Cookie 内容；抖音失败时记录平台要求新鲜 Cookie 的错误类别。
