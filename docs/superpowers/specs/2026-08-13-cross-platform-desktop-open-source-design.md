# VIDPARSE 跨平台桌面化与开源发布设计

## 目标

在保留现有 FastAPI 后端、HTML/CSS/JavaScript 界面和视频处理能力的基础上，增加跨平台桌面窗口与可重复的开源发布流程。最终支持 Windows 10/11 和 macOS：普通用户下载发布包后双击运行，开发者仍可从源码启动和测试。

## 交付形态

- 源码运行：保留 Python + FastAPI 的开发模式，可选择浏览器访问本地服务。
- 桌面运行：使用 pywebview 创建独立窗口，窗口内部加载本地 FastAPI 页面，不再依赖外部浏览器。
- Windows：使用 PyInstaller 生成可运行程序，并提供便携压缩包；暂不要求代码签名。
- macOS：使用 PyInstaller 生成 `.app`，提供压缩包；由于没有 Apple Developer 账号，不做签名和公证，并在发布说明中写明首次打开方式。

## 运行结构

桌面启动器启动 FastAPI 后端，绑定本机随机空闲端口，等待健康检查成功后创建 pywebview 窗口。窗口关闭时停止服务和后台任务。开发模式仍使用固定端口和现有启动脚本，方便调试。

应用数据不写入安装目录：Windows 默认使用 `%LOCALAPPDATA%/VIDPARSE`，macOS 默认使用 `~/Library/Application Support/VIDPARSE`。数据目录包含数据库、下载文件、日志和模型缓存；Cookie 等敏感配置只从环境变量或用户选择的路径读取。

## 开源仓库

仓库补充 MIT `LICENSE`、完整中文 README、`CONTRIBUTING.md`、`SECURITY.md`、`.env.example`、GitHub Actions 测试工作流和 PyInstaller 配置。README 必须覆盖安装、开发运行、桌面包下载、FFmpeg、可选语音识别、数据目录、平台限制、macOS 未签名提示和内容授权边界。

仓库不得提交 `.venv`、数据库、下载媒体、日志、Cookie、模型、桌面 `.lnk` 文件或本机绝对路径。应用图标只保留一个正式资源。

## 配置与兼容性

- 移除默认的开发者私有模型路径，改为平台数据目录或环境变量。
- 增加可配置的 host、port、数据目录和模型目录。
- 保留本机绑定默认值，避免桌面应用意外暴露到局域网。
- 增加健康检查，用于启动器等待后端就绪和用户排错。
- 缺少 FFmpeg、可选转写依赖、端口冲突和模型不可用时提供明确错误信息。

## 验证标准

- 现有非 live 测试全部通过。
- 从干净虚拟环境按 README 完成安装并启动源码模式。
- Windows 10/11 包能创建桌面窗口、加载首页并在关闭窗口后退出服务。
- macOS 包能启动未签名应用；README 的首次打开步骤可复现。
- 两个平台的用户数据均写入平台数据目录，源码目录不会产生运行时数据。
- GitHub Actions 在 Windows 和 macOS runner 上运行离线测试。
