# VIDPARSE

![VIDPARSE 主界面](assets/vidparse-main.png)

VIDPARSE 是一个运行在本机的视频素材解析工具。它把“复制视频链接、等待解析、下载媒体、提取音频、整理文案”集中到一个界面里，适合内容整理、素材备份、字幕初稿和个人资料归档。

它默认只在本机运行，不把视频上传到项目作者的服务器；任务记录、下载文件和语音模型都保存在你自己的电脑上。

## 它能做什么

- 解析公开可访问的抖音、B 站链接或分享文案。
- 探测可用清晰度，让你选择后再下载视频。
- 预览并下载视频封面和媒体文件。
- 上传本地 MP4、WebM、MOV、MKV 视频继续处理。
- 从视频中提取 M4A 音频。
- 使用可选的 faster-whisper 生成 TXT 文案和逐句 SRT 字幕。
- 保留最近任务，失败后可以重试，完成后可以手动删除。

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

打开 GitHub 的 **Releases** 页面，下载对应系统的压缩包：

### Windows 10/11

1. 下载 `VIDPARSE-windows.zip`。
2. 解压到任意目录。
3. 双击 `VIDPARSE.exe`。
4. 软件会打开独立窗口，不需要安装 Python。

### macOS

1. 下载 `VIDPARSE-macos.zip` 并解压。
2. 将 `VIDPARSE.app` 移到“应用程序”或其他目录。
3. 本版本是未签名应用，首次打开请在 Finder 中右键应用，选择“打开”，再确认一次。

桌面版自带 FFmpeg。语音转写模型不会塞进安装包，第一次使用转写时会下载到本机数据目录，因此首次转写需要网络和额外磁盘空间。

## 第一次使用

### 解析链接

1. 在抖音或 B 站复制公开分享链接，或复制完整分享文案。
2. 打开 VIDPARSE，将内容粘贴到输入框。
3. 点击“开始解析”。
4. 等待任务完成，检查标题、作者、时长和清晰度。
5. 选择清晰度后点击下载。

链接必须是公开可访问内容。需要登录、会员权限、地区限制或 DRM 的内容不会被绕过。

### 抖音授权（高级选项）

Cookie 不是首次使用的必需配置。VIDPARSE 会先匿名解析；只有抖音明确要求登录时，页面错误区域才会提供“导入 Cookie 并重试”，设置中的“高级选项”也可以查看状态、替换或删除本机保存的授权。

如果需要导入，请只导出抖音域的 Netscape 格式 `cookies.txt`，不要把浏览器完整 Cookie 数据库交给程序。VIDPARSE 只保留 `douyin.com` 及其子域的 Cookie，保存到本机数据目录，不上传到 VIDPARSE 服务，也不会显示在页面、日志或任务记录中。解析时使用临时只读快照，防止平台响应改写保存的 Cookie；导入和删除也只接受本机 VIDPARSE 界面的请求。Cookie 属于敏感凭据，不要发送给他人或提交到 Git；它会过期，失效后请重新导出并替换。

### 上传本地视频

1. 点击“选择文件”。
2. 选择 MP4、WebM、MOV 或 MKV 文件。
3. 点击“上传视频”。
4. 上传完成后可以预览、下载、提取音频或开始转写。

默认单个上传文件上限为 500 MB，可通过 `APP_MAX_UPLOAD_BYTES` 调整。

### 提取音频和文案

- 点击“提取音频”生成 M4A 文件。
- 点击“提取语音文案”生成可复制的 TXT 文本。
- 转写完成后可以下载逐句 SRT 字幕。
- 没有 NVIDIA CUDA 环境时会自动使用 CPU，结果通常更慢但仍可运行。

## 源码运行

适合想参与开发、调试或自行构建桌面包的用户。需要 Python 3.11 或更高版本。

### Windows PowerShell

```powershell
git clone <你的仓库地址>
cd 视频提取器
python -m venv .venv
.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\run.ps1
```

然后访问 `http://127.0.0.1:8001`。这是浏览器开发模式，关闭 PowerShell 窗口会停止服务。

### macOS/Linux

```bash
git clone <你的仓库地址>
cd 视频提取器
python3 -m venv .venv
.venv/bin/python -m pip install -e '.[dev]'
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

桌面包会携带 FFmpeg。源码模式中，如果系统没有 FFmpeg，请安装后加入 `PATH`，或者设置：

```powershell
$env:APP_FFMPEG_PATH = "C:\ffmpeg\bin"
```

语音转写是可选依赖：

```powershell
.venv\Scripts\python.exe -m pip install -e ".[transcription]"
```

首次转写会下载 `large-v3-turbo` 模型。模型文件可能占用数 GB 空间，可通过 `APP_WHISPER_MODEL_DIR` 修改位置。

## 数据、隐私和配置

VIDPARSE 默认只监听 `127.0.0.1`，适合个人本机使用。不要在没有认证和网络隔离的情况下把它改成公网地址。

默认数据目录：

- Windows：`%LOCALAPPDATA%\VIDPARSE`
- macOS：`~/Library/Application Support/VIDPARSE`
- Linux：`~/.local/share/vidparse`

数据目录包含任务数据库、下载文件、日志和模型缓存。删除应用程序不会自动删除这些数据；想释放空间时，请在应用中删除任务或手动清理数据目录。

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

请不要提交 Cookie、私密链接、个人视频、数据库或模型文件。

## 常见问题

### 点击后没有反应

确认应用没有被安全软件拦截，并检查是否已有同名进程。源码模式请查看终端中的错误信息；桌面版可以先运行 `/health` 对应的本地服务检查。

### 为什么解析失败

平台规则会变化。链接可能需要登录、已经失效、受地区限制，或不是公开分享链接。VIDPARSE 不绕过这些限制。若页面明确提示抖音需要访问授权，可在错误区域使用“导入 Cookie 并重试”；这属于可选的高级功能，匿名解析仍然是默认路径。

### 为什么没有音频或合并失败

通常是 FFmpeg 缺失。桌面包应自带 FFmpeg；源码模式请安装 FFmpeg 或设置 `APP_FFMPEG_PATH`。

### 为什么转写很慢

首次运行需要下载模型；没有 CUDA 时会使用 CPU。可以先用较小模型测试，或在配置中修改 `APP_WHISPER_MODEL_NAME`。

### macOS 提示无法验证开发者

这是因为应用没有 Apple Developer 签名。请在 Finder 中右键应用，选择“打开”，再确认允许运行。

## 开发、测试和打包

```powershell
.venv\Scripts\python.exe -m pytest -m "not live" -q
.venv\Scripts\python.exe -m pip install -e ".[desktop]"
.venv\Scripts\python.exe scripts\build_desktop.py
```

Windows 构建结果在 `dist\VIDPARSE`；macOS 必须在 macOS 上构建。GitHub Actions 提供 Windows/macOS 测试和手动桌面构建工作流。

## 使用边界

仅处理公开可访问或你已获得授权的内容。请遵守平台规则和当地法律；本项目不移除作者水印，不绕过付费、私密、会员、登录或 DRM 限制。

## 开源许可

本项目以 [MIT License](LICENSE) 发布。贡献方式见 [CONTRIBUTING.md](CONTRIBUTING.md)，安全问题见 [SECURITY.md](SECURITY.md)，发布步骤见 [docs/releasing.md](docs/releasing.md)。
