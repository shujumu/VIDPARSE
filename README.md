# 视频素材解析

支持抖音和 B 站公开链接及分享文案解析，下载平台公开提供的原始可用媒体流。也可上传本地视频，继续提取音频和识别语音文案。

## 使用边界

只处理公开可访问或用户已获得授权的内容。不移除作者嵌入画面的水印，不绕过付费、私密、会员或 DRM 限制。平台规则变化、登录要求或地区限制可能导致部分链接暂时无法解析。

## 环境

- Python 3.11+
- FFmpeg，B 站分离音视频合并需要

## 安装

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -e ".[dev]"
```

需要本地语音转文字时，安装可选依赖：

```powershell
.venv\Scripts\python.exe -m pip install -e ".[dev,transcription]"
```

FFmpeg 不在 `PATH` 时，可指定可执行文件或 `bin` 目录：

```powershell
$env:APP_FFMPEG_PATH = "C:\ffmpeg\bin"
```

## 启动

```powershell
.\run.ps1
```

打开 `http://127.0.0.1:8001`。

## 使用方法

1. 粘贴抖音或 B 站的公开分享链接，点击“开始解析”。
2. 解析完成后，在页面列出的可用清晰度中选择一项。
3. 点击“下载所选画质”，等待视频处理完成。
4. 处理完成后可在线预览，或下载视频和封面。
5. 也可单独提取 M4A 音频，或将视频语音识别为可复制、可下载的 TXT 文案和逐句 SRT 字幕。
6. 最近任务会在本机保留 7 天，可从列表恢复结果或手动删除任务及其文件。

本地上传的视频不需要选择清晰度，可直接预览、下载、提取音频和识别文案。音频或转写失败不会清空已经完成的结果，可在原位置重试。

## 配置

- `APP_DATA_DIR`：数据库和下载文件目录，默认 `data`
- `APP_MAX_WORKERS`：并发下载任务数，默认 `2`
- `APP_JOB_TTL_HOURS`：任务记录和文件保留小时数，默认 `168`（7 天）
- `APP_MAX_UPLOAD_BYTES`：本地上传大小上限，默认 `524288000`
- `APP_FFMPEG_PATH`：FFmpeg 可执行文件或目录
- `APP_COOKIES_FILE`：用户自行导出的 Netscape Cookie 文件；抖音要求新鲜 Cookie 时使用
- `APP_WHISPER_MODEL_DIR`：语音识别模型目录，默认 `D:\AI_Models\faster-whisper`
- `APP_WHISPER_MODEL_NAME`：语音识别模型，默认 `large-v3-turbo`

首次提取语音文案时会自动下载模型到 D 盘，文件约数 GB。程序会优先使用可用的 NVIDIA GPU；缺少 CUDA 12/cuDNN 推理运行库时会自动切换到 CPU，识别速度会明显变慢，但不影响视频和音频下载。

## 测试

```powershell
.venv\Scripts\python.exe -m pytest -m "not live" -q
```

真实平台探测需要提供当前可公开访问的链接：

```powershell
$env:TEST_DOUYIN_URL = "https://v.douyin.com/实际短链/"
$env:TEST_BILIBILI_URL = "https://www.bilibili.com/video/实际BV号"
.venv\Scripts\python.exe -m pytest -m live -q
```
