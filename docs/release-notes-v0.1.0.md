# VIDPARSE v0.1.0

VIDPARSE 是一个本地运行的视频素材解析工具，面向需要整理公开网络视频或处理本地视频的个人用户。

## 主要能力

- 公开抖音、B 站链接和分享文案解析
- 可用清晰度探测与选择
- 视频、封面和音频下载
- 本地 MP4、WebM、MOV、MKV 上传
- M4A 音频提取
- TXT 文案和逐句 SRT 字幕导出
- 最近任务记录、失败重试和手动清理
- Windows 10/11 与 macOS 桌面包

## 下载

- `VIDPARSE-windows.zip`：解压后运行 `VIDPARSE.exe`
- `VIDPARSE-macos.zip`：解压后打开 `VIDPARSE.app`

macOS 版本当前为未签名应用。首次打开请在 Finder 中右键应用，选择“打开”，再确认允许。

## 重要说明

- 默认只监听本机，不是公网服务。
- 只处理公开可访问或已获授权的内容。
- 不绕过登录、会员、付费、私密、地区或 DRM 限制。
- FFmpeg 随桌面包提供；语音模型在首次转写时下载。
- Windows 桌面包已在本地完成启动和 `/health` 验证；macOS 构建由 GitHub Actions 生成，发布前未在真实 Mac 上完成 GUI 验收。

## 校验文件

发布者应在这里填写 Windows/macOS 压缩包的 SHA-256 值。
