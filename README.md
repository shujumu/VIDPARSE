# VIDPARSE

本地运行的视频素材解析工具。支持公开抖音、B 站链接解析和本地视频上传，可下载可用媒体流、提取音频并生成语音文案与 SRT 字幕。

![VIDPARSE 图标](assets/vidparse.png)

## 使用边界

仅处理公开可访问或你已获得授权的内容。请遵守平台规则和当地法律；本项目不移除作者嵌入画面的水印，不绕过付费、私密、会员、登录或 DRM 限制。不要提交或公开 Cookie、私密链接、个人视频和任务数据库。

## 下载桌面版

发布后可从 GitHub Releases 下载对应系统的压缩包：

- Windows 10/11：解压后运行 `VIDPARSE.exe`。
- macOS：下载并解压 `.app` 包。当前为未签名应用，首次打开时请在 Finder 中右键应用并选择“打开”，再确认允许。

桌面窗口关闭后，本地服务会自动停止。桌面包会自带 FFmpeg；包含语音转写依赖的完整包体较大，模型首次使用时仍会下载到本机数据目录。

## 从源码运行

需要 Python 3.11+。Windows PowerShell 示例：

```powershell
git clone <your-repository-url>
cd 视频提取器
python -m venv .venv
.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\run.ps1
```

运行后访问 `http://127.0.0.1:8001`。`run.ps1` 是浏览器开发模式；关闭 PowerShell 窗口会停止服务。

启动桌面开发模式：

```powershell
.venv\Scripts\python.exe -m pip install -e ".[desktop]"
.venv\Scripts\vidparse-desktop.exe
```

macOS/Linux shell 示例：

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e '.[dev]'
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8001
```

## 可选功能

### FFmpeg

桌面包会携带 FFmpeg。源码模式中，B 站分离音视频合并和本地音频提取需要 FFmpeg：先把它加入 `PATH`，或设置 `APP_FFMPEG_PATH`。

```powershell
$env:APP_FFMPEG_PATH = "C:\ffmpeg\bin"
```

### 语音转写

转写功能需要可选依赖：

```powershell
.venv\Scripts\python.exe -m pip install -e ".[transcription]"
```

首次转写会下载模型。没有 CUDA 运行库时会自动改用 CPU，速度会更慢。

## 数据与配置

默认只监听本机 `127.0.0.1`，不要在没有认证和网络隔离的情况下改为公网地址。

| 配置 | 默认值 | 用途 |
| --- | --- | --- |
| `APP_DATA_DIR` | 平台用户数据目录 | 数据库、媒体、日志、模型 |
| `APP_HOST` | `127.0.0.1` | 服务监听地址 |
| `APP_PORT` | `8001` | 浏览器开发模式端口 |
| `APP_MAX_WORKERS` | `2` | 后台任务并发数 |
| `APP_JOB_TTL_HOURS` | `168` | 任务和媒体保留时间 |
| `APP_MAX_UPLOAD_BYTES` | `524288000` | 本地上传上限 |
| `APP_FFMPEG_PATH` | 空 | FFmpeg 文件或目录 |
| `APP_COOKIES_FILE` | 空 | 用户自行导出的 Netscape Cookie 文件 |
| `APP_WHISPER_MODEL_DIR` | `<数据目录>/models` | 语音模型缓存目录 |
| `APP_WHISPER_MODEL_NAME` | `large-v3-turbo` | 语音模型名称 |

默认数据目录：Windows 为 `%LOCALAPPDATA%\VIDPARSE`；macOS 为 `~/Library/Application Support/VIDPARSE`。删除应用本体不会自动删除这些数据。

## 测试与打包

```powershell
.venv\Scripts\python.exe -m pytest -m "not live" -q
.venv\Scripts\python.exe -m pip install -e ".[desktop]"
.venv\Scripts\python.exe scripts\build_desktop.py
```

Windows 构建结果在 `dist\VIDPARSE`。macOS 必须在 macOS 上构建；仓库的 GitHub Actions 会分别在 Windows 和 macOS runner 上测试和生成构建 artifact。

## 开源许可

本项目以 [MIT License](LICENSE) 发布。贡献方式见 [CONTRIBUTING.md](CONTRIBUTING.md)，安全问题请见 [SECURITY.md](SECURITY.md)。
