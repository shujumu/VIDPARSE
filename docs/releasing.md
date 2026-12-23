# 发布 VIDPARSE

## 发布前

1. 更新 `pyproject.toml` 中版本号和 `CHANGELOG.md`。
2. 在干净虚拟环境安装 `.[dev,desktop,transcription,mcp]`，运行以下命令。

   ```powershell
   python -m pytest -m "not live" -q
   python scripts\build_desktop.py
   ```

3. 检查 Git 状态，确认没有 Cookie、数据库、个人视频、日志、模型、`build/` 或 `dist/` 被提交。仅保留测试用的合成短片。
4. 在 GitHub Actions 手动触发 **Build Desktop Packages**，下载 Windows 与 macOS artifact。
5. 为每个 ZIP 生成并发布 SHA-256：

   ```powershell
   Get-FileHash .\VIDPARSE-windows.zip -Algorithm SHA256
   ```

   macOS 可使用 `shasum -a 256 VIDPARSE-macos.zip`。

## 平台验收

### Windows 10/11

1. 在未安装 Python 的 Windows 10/11 机器解压 `VIDPARSE-windows.zip`。
2. 运行 `VIDPARSE.exe`，确认独立窗口出现且首页可加载。
3. 上传一个小视频，确认可预览；关闭窗口后确认本地服务端口和 `VIDPARSE.exe` 进程退出。
4. 确认数据保存在 `%LOCALAPPDATA%\VIDPARSE`，而不是应用目录。
5. 按 [MCP 接入说明](mcp.md) 在未打开桌面窗口时连接 `VIDPARSE-MCP.exe`。检查工具列表、导入、标题与正文、导出和重启后任务状态。发布前核对随包第三方程序的许可证与源代码提供要求。

### macOS

1. 在 macOS 上解压 `VIDPARSE-macos.zip`，确认 `VIDPARSE.app` 存在。
2. 当前版本为未签名应用：首次运行时在 Finder 右键应用，选择“打开”，再确认允许。
3. 确认窗口可加载、关闭窗口后服务退出，数据写入 `~/Library/Application Support/VIDPARSE`。
4. 至少在一台 Apple Silicon 或 Intel Mac 上实测；另一个架构未验证时，Release 标记为预发布并写明限制。

## 发布与回滚

1. 创建带版本号的 GitHub Release，上传两个 ZIP、SHA-256 值和版本说明。
2. Release 说明必须包括：支持 Windows 10/11 和 macOS、未签名 macOS 首次打开步骤、默认仅监听本机、内容授权边界和已知限制。
3. 发布后若发现严重问题，将 Release 标记为预发布或删除发布附件；创建修复版本，不替换已发布文件。
