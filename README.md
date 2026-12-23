# VIDPARSE

[十个平台](#可识别的平台) · [本机使用](#第一次使用) · [让 AI 调用](docs/mcp.md) · [验证记录](docs/verification.md)

![VIDPARSE 主界面](assets/vidparse-main.png)

VIDPARSE 是本机视频提取器。粘贴一条作品分享文案，先查看标题、正文和可用画质，再按需保存视频、封面、音频和字幕。也可以让支持 MCP 的 AI 客户端直接完成这些操作。

解析时电脑直接访问作品平台。任务、下载文件和语音模型保存在本机。通过 AI 使用时，返回的文字、文件路径等会交给你选用的 AI 客户端。

## 它能做什么

- 识别十个平台的单条作品链接和分享文案，支持 X 同一帖子中的多段视频分别选取。
- 单独提取作品标题和正文，保留原文换行，支持复制和保存 UTF-8 TXT。
- 提供 17 个 MCP 工具和两个只读资源入口，AI 可以查询、下载、导出或重试任务。
- 探测可用清晰度，让你选择后再下载视频。
- 预览并下载视频封面和媒体文件。
- 上传本地 MP4、WebM、MOV、MKV 视频继续处理。
- 从视频中提取 M4A 音频。
- 使用可选的 faster-whisper 生成 TXT 文案和逐句 SRT 字幕。
- 最近任务显示缩略图和状态，解析可在后台继续，失败后可以重试。默认保留 7 天，启动时清理过期缓存。

## 可识别的平台

| 平台 | 支持的链接类型 | 2026-12-21 本机匿名样例 |
| --- | --- | --- |
| X（Twitter） | x.com、twitter.com、/video/2 等指定片段、指向 X 的 t.co | 已下载，也可按片段选择 |
| 哔哩哔哩 | BV、av、单集、b23.tv | 已下载并合并音视频 |
| YouTube | watch、Shorts、youtu.be | 首轮下载完成，同日复测要求登录验证 |
| Instagram | Reel、带视频的帖子 | 已下载，测试片段无音轨 |
| TikTok | 视频、vm 和 vt 分享短链 | 部分样例可下载 |
| 微博 | 视频微博、微博视频号、移动版详情 | 已下载 |
| Vimeo | 视频详情、官方播放器、播放器域名下的公开 MP4 文件链接 | 普通页 360p、文件链接 720p 已下载，受保护的流不可用 |
| 抖音 | 作品、v.douyin.com 分享短链、带 modal_id 的页面 | 作品页和短链均已下载，保留分享版本的画质和水印 |
| 小红书 | 视频笔记、xhslink.com 和 xhslink.cn 分享短链 | 两种短链和电脑作品页均已下载，旧短链可能过期 |
| Reddit | 视频帖、redd.it、v.redd.it、站内播放器 | 直链和播放器均已下载，普通帖样例要求账户验证 |

[查看测试方法、样例结果和限制](docs/verification.md) · [解析器和开源项目来源](docs/credits.md)

这些结果仅表示本轮样例的实际表现。单条作品可能因权限、地区、登录状态或平台变化而无法提取。下载的是平台提供的可用版本，可能已被压缩。暂不支持合集、主页、直播或批量下载。

## 适合怎样使用

```text
复制公开链接
    ↓
粘贴到 VIDPARSE
    ↓
查看标题、作者、时长和可用清晰度
    ↓
选择清晰度并下载
    ↓
按需提取音频或生成 TXT/SRT 文案
```

本地视频则可以跳过链接解析，直接上传后预览、提取音频或转写。

## 下载桌面版

请先核对 [GitHub Releases](https://github.com/shujumu/VIDPARSE/releases) 中的版本。0.3.0 已提供构建配置和源码，尚未单独发布安装包。可用下方源码方式运行或通过 GitHub Actions 构建。

### Windows 10/11

1. 如果已拿到完整应用目录，可以直接执行第 3 步。
2. 若拿到压缩包，请先完整解压，保留程序旁的 `_internal` 文件夹。
3. 双击 `VIDPARSE.exe`。
4. 软件会打开独立窗口，不需要安装 Python。

### macOS

1. 取得 macOS 构建产物后，解压 `VIDPARSE-macos.zip`。
2. 将 `VIDPARSE.app` 移到“应用程序”或其他目录。
3. 本版本是未签名应用，首次打开请在 Finder 中右键应用，选择“打开”，再确认一次。

桌面版自带 FFmpeg。语音转写模型不会塞进安装包，第一次使用转写时会下载到本机数据目录，因此首次转写需要网络和额外磁盘空间。

## 第一次使用

### 解析链接

1. 在上表中的平台复制单条作品链接或完整分享文案。
2. 打开 VIDPARSE，将内容粘贴到输入框。
3. 点击“开始解析”。
4. 等待任务完成，检查标题、作者、时长和清晰度。
5. 若帖子包含多个可选视频，先查看缩略图和时长，选择对应片段，再选画质并点击“下载视频”。在前台完成时会自动请求保存，回到历史任务也可再次保存。

链接必须是公开可访问内容。需要登录、会员权限、地区限制或 DRM 的内容不会被绕过。

抖音、小红书建议从作品页点“分享 → 复制链接”，把完整文案粘进来，保留地址中的参数。若只提供一个分享版本，可直接点“下载视频”，保存后查看文件实际尺寸。小红书图文笔记会单独提示。短链回到首页或提示失效时，从原作品重新分享即可。

抖音和小红书的分享链接在本机解析，不提交给第三方解析站。程序最多复用 3 分钟内的 16 条公开解析结果，减少重复访问。临时媒体地址仅在进程中复用。你粘贴的作品地址及必要参数随本机任务保留，请勿发送任务数据库给他人。

### 提取标题和正文

解析完成后，点“提取标题”或“提取正文”即可预览、复制或保存 TXT，无需先下载视频。平台只提供文案时，标题可能取自正文首行，弹窗会标明。没有正文时按钮显示“暂无正文”。本地视频以文件名作为标题。需要把人声转成文字时，使用“提取字幕”。

程序接口可用 `GET /api/jobs/{job_id}/text` 读取标题、来源、正文和标签。在末尾加 `/title` 或 `/body` 可下载对应 TXT。缺失内容返回 404。

### 让 AI 自动调用

配好一次就可以对 AI 说“提取这条链接的标题和正文，把封面和正文保存到电脑”。Windows 客户端可直接启动同目录的 `VIDPARSE-MCP.exe`，无需打开桌面窗口。源码用户可在虚拟环境中安装 `.[mcp]` 后运行 `vidparse-mcp`。详见 [MCP 接入与完整工具列表](docs/mcp.md)。

### 抖音授权（高级选项）

Cookie 不是首次使用的必需配置。VIDPARSE 会先匿名解析；只有抖音明确要求登录时，页面错误区域才会提供“导入 Cookie 并重试”，设置中的“高级选项”也可以查看状态、替换或删除本机保存的授权。

如果需要导入，请只导出抖音域的 Netscape 格式 `cookies.txt`，不要把浏览器完整 Cookie 数据库交给程序。VIDPARSE 只保留 `douyin.com` 及其子域的 Cookie，保存到本机数据目录，不上传到 VIDPARSE 服务，也不会显示在页面、日志或任务记录中。解析时使用临时只读快照，防止平台响应改写保存的 Cookie；导入和删除也只接受本机 VIDPARSE 界面的请求。Cookie 属于敏感凭据，不要发送给他人或提交到 Git；它会过期，失效后请重新导出并替换。

### 上传本地视频

1. 在首页切换到“本地导入”。
2. 选择 MP4、WebM、MOV 或 MKV 文件。
3. 点击“导入视频”。
4. 上传完成后可以预览、下载、提取音频或开始转写。

默认单个上传文件上限为 500 MB，可通过 `APP_MAX_UPLOAD_BYTES` 调整。

### 提取音频和文案

- 点击“提取音频”生成 M4A 文件。
- 点击“提取字幕”，程序会自动识别语言，生成可复制的文本。检测到视频没有音轨时会隐藏音频和字幕操作。
- 转写完成后可以下载逐句 SRT 字幕。
- 没有 NVIDIA CUDA 环境时会自动使用 CPU，结果通常更慢但仍可运行。

## 源码运行

适合想参与开发、调试或自行构建桌面包的用户。需要 Python 3.11 或更高版本。

### Windows PowerShell

```powershell
git clone https://github.com/shujumu/VIDPARSE.git
cd VIDPARSE
python -m venv .venv
.venv\Scripts\python.exe -m pip install -e ".[dev,mcp]"
.\run.ps1
```

然后访问 `http://127.0.0.1:8001`。这是浏览器开发模式，关闭 PowerShell 窗口会停止服务。

### macOS/Linux

```bash
git clone https://github.com/shujumu/VIDPARSE.git
cd VIDPARSE
python3 -m venv .venv
.venv/bin/python -m pip install -e '.[dev,mcp]'
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8001
```

### 源码启动桌面窗口

```powershell
.venv\Scripts\python.exe -m pip install -e ".[desktop]"
.venv\Scripts\vidparse-desktop.exe
```

macOS/Linux 使用：

```bash
.venv/bin/python -m pip install -e '.[desktop]'
.venv/bin/python -m app.desktop
```

## FFmpeg 和语音转写

桌面包会携带 FFmpeg。部分 YouTube 视频还需要系统安装可用的 [Node.js 或 Deno 运行时](https://github.com/yt-dlp/yt-dlp/wiki/EJS)。源码模式中，如果系统没有 FFmpeg，可将它加入 `PATH`，或手动配置路径。

```powershell
$env:APP_FFMPEG_PATH = "C:\ffmpeg\bin"
```

语音转写是可选依赖：

```powershell
.venv\Scripts\python.exe -m pip install -e ".[transcription]"
```

首次转写默认下载 `large-v3-turbo` 模型，可能需要数 GB 空间。用 `APP_WHISPER_MODEL_DIR` 修改缓存位置或将 `APP_WHISPER_MODEL_NAME` 指向已有的完整 faster-whisper 模型目录。语音识别结果建议人工校对。

## 数据、隐私和配置

VIDPARSE 默认只监听 `127.0.0.1`，适合个人本机使用。不要在没有认证和网络隔离的情况下把它改成公网地址。

默认数据目录：

- Windows：`%LOCALAPPDATA%\VIDPARSE`
- macOS：`~/Library/Application Support/VIDPARSE`
- Linux：`~/.local/share/vidparse`

数据目录包含任务数据库、下载缓存、已导入的本地授权和模型缓存。单独保存的副本不随任务删除。MCP 的任务在独立的 `mcp` 子目录中，和桌面版分开。

| 配置 | 默认值 | 作用 |
| --- | --- | --- |
| `APP_DATA_DIR` | 平台用户数据目录 | 修改数据库和文件保存位置 |
| `APP_HOST` | `127.0.0.1` | 修改服务监听地址 |
| `APP_PORT` | `8001` | 修改浏览器开发模式端口 |
| `APP_MAX_WORKERS` | `2` | 后台任务并发数 |
| `APP_JOB_TTL_HOURS` | `168` | 任务和文件保留小时数 |
| `APP_MAX_UPLOAD_BYTES` | `524288000` | 单个上传文件大小上限 |
| `APP_FFMPEG_PATH` | 空 | FFmpeg 文件或目录 |
| `APP_COOKIES_FILE` | 空 | 开发者显式指定的 Netscape Cookie 文件；优先于页面高级选项 |
| `APP_WHISPER_MODEL_DIR` | `<数据目录>/models` | 语音模型目录 |
| `APP_WHISPER_MODEL_NAME` | `large-v3-turbo` | 语音模型名称 |
| `APP_MCP_IMPORT_DIR` | `~/Downloads` | 允许 AI 导入本地视频的目录 |
| `APP_MCP_EXPORT_DIR` | `~/Downloads/VIDPARSE` | AI 导出的文件副本 |

请不要提交 Cookie、私密链接、个人视频、数据库或模型文件。

## 常见问题

### 点击后没有反应

确认应用没有被安全软件拦截，并检查是否已有同名进程。源码模式请查看终端中的错误信息；桌面版可以先运行 `/health` 对应的本地服务检查。

### 为什么解析失败

平台规则会变化。链接可能需要登录、已经失效、受地区限制，或不是公开分享链接。VIDPARSE 不绕过这些限制。若页面明确提示抖音需要访问授权，可在错误区域使用“导入 Cookie 并重试”；这属于可选的高级功能，匿名解析仍然是默认路径。

### 为什么没有音频或合并失败

先检查原片是否有音轨，再到设置查看音视频处理组件是否可用。源码模式请安装 FFmpeg 或设置 `APP_FFMPEG_PATH`。部分浏览器无法预览特定编码，下载后可用本地播放器确认。

### 为什么转写很慢

首次运行需要下载模型；没有 CUDA 时会使用 CPU。可以先用较小模型测试，或在配置中修改 `APP_WHISPER_MODEL_NAME`。

### macOS 提示无法验证开发者

这是因为应用没有 Apple Developer 签名。请在 Finder 中右键应用，选择“打开”，再确认允许运行。

## 开发、测试和打包

```powershell
.venv\Scripts\python.exe -m pytest -m "not live" -q
.venv\Scripts\python.exe -m pip install -e ".[desktop,transcription,mcp]"
.venv\Scripts\python.exe scripts\build_desktop.py
```

默认打包脚本会清理旧的 `build` 和 `dist` 目录，请提前保留需要的旧产物。Windows 构建结果在 `dist\VIDPARSE`，macOS 需要在 macOS 上构建。可通过 GitHub Actions 手动构建双平台桌面包。

联网探测测试仅使用显式设置的样例。可设置 `TEST_X_URL`、`TEST_YOUTUBE_URL` 等 `TEST_<平台英文标识>_URL` 后运行 `python -m pytest -m live`，未指定的站点会跳过。该测试只探测媒体信息，下载是否成功需要另外验证。

## 使用边界

仅处理公开可访问或你已获得授权的内容。请遵守平台规则和当地法律；本项目不移除作者水印，不绕过付费、私密、会员、登录或 DRM 限制。

## 开源许可

本项目原创代码以 [MIT License](LICENSE) 发布。第三方程序、图标及其各自的许可见[组件与素材说明](docs/credits.md)。贡献方式见 [CONTRIBUTING.md](CONTRIBUTING.md)，安全问题见 [SECURITY.md](SECURITY.md)，发布步骤见 [docs/releasing.md](docs/releasing.md)。
