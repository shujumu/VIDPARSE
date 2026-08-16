# 抖音 Cookie 导入设计

## 目标

当抖音对公开链接要求近期 Cookie 时，VIDPARSE 允许用户显式导入 Netscape 格式的 `cookies.txt`，并在本机完成解析。匿名解析仍是默认路径，Cookie 不上传到任何 VIDPARSE 服务、不写入日志，也不进入 Git。

## 用户流程

1. 用户照常粘贴抖音分享文案并开始解析。
2. VIDPARSE 先匿名请求，避免不必要地使用凭据。
3. 若 `yt-dlp` 返回 `Fresh cookies`、`cookies are needed` 或同类错误，页面显示“抖音需要访问授权”，并提供“导入 Cookie”入口。
4. 用户选择本机 `cookies.txt` 后，应用只保留抖音域名的 Cookie，保存到本机应用数据目录，并自动重试刚才的解析。
5. 折叠的“高级选项”显示 Cookie 是否已配置，允许替换或删除；首次使用和普通解析流程不展示 Cookie 要求，也不显示 Cookie 内容。

## 后端设计

新增三个本地 API：

- `GET /api/settings/douyin-cookies`：只返回 `configured` 和页面是否可修改的 `editable` 状态。
- `POST /api/settings/douyin-cookies`：接收不超过 1 MiB 的 Netscape Cookie 文件，验证格式，筛选 `douyin.com` 与其子域，原子写入应用数据目录。
- `DELETE /api/settings/douyin-cookies`：删除由 VIDPARSE 管理的 Cookie 文件，并让后续解析恢复匿名模式。

托管文件位于 `<data_dir>/auth/douyin-cookies.txt`。启动时若文件存在，解析器自动使用；导入或删除后，当前进程中的解析器立即更新，无需重启。托管文件只用于抖音任务，每次解析先创建独立的只读输入快照，避免 `yt-dlp` 把平台响应 Cookie 回写托管文件，也避免在途任务覆盖用户刚完成的替换或删除。`APP_COOKIES_FILE` 仍作为开发者显式配置保留，其优先级高于托管文件，且不会被页面修改。

Cookie 解析使用 Netscape 文件的制表符字段，不读取浏览器数据库，不尝试绕过 Chrome/DPAPI。保存时重新生成只含抖音域条目的 Netscape 文件，避免把其他网站凭据带入 VIDPARSE 数据目录。

## 前端设计

Cookie 管理入口放在默认收起的“高级选项”中，避免让普通用户误以为 Cookie 是必需配置。错误区域仅根据 `LOGIN_REQUIRED` 显示专用操作，而不是笼统提示资源不可访问：

- 文案说明抖音近期可能要求 Cookie。
- 文案明确说明这是可选的本地高级授权，并提醒 Cookie 属于敏感凭据。
- “导入 Cookie”按钮调用隐藏的文件选择器。
- 上传成功后自动重新提交原分享文案，创建新的解析任务。
- 高级选项中显示“已配置/未配置”，并提供“替换”和“删除”命令。

普通解析错误不显示 Cookie 操作。应用不自动读取 Chrome 或其他浏览器的 Cookie；界面不展示文件原始路径或 Cookie 内容。

## 安全与隐私

- 所有接口只绑定本机 FastAPI 服务；桌面版继续监听 `127.0.0.1`。
- Cookie 状态变更接口拒绝非回环客户端、跨站来源和缺少 VIDPARSE 本机界面请求头的调用。
- 上传大小限制为 1 MiB，拒绝空文件、非 Netscape 格式和不含抖音域条目的文件。
- Cookie 内容不进入响应、日志、任务数据库、异常信息或测试快照。
- `yt-dlp` 只接触操作级临时快照，退出后立即删除；不会直接持久化托管 Cookie。
- 托管文件路径已由应用数据目录隔离；项目 `.gitignore` 继续排除本地数据和 Cookie 文件。
- README 明确 Cookie 属于敏感凭据、会过期，用户应只导出抖音域 Cookie，并可随时在应用中删除。

## 错误处理

- 文件格式错误：返回 422，并说明需要 Netscape `cookies.txt`。
- 文件过大：返回 413。
- 文件不含抖音域 Cookie：返回 422。
- 写入失败：返回 500，但不包含 Cookie 内容。
- Cookie 已过期或仍被抖音拒绝：保留 `LOGIN_REQUIRED`，提示重新导出并替换。

## 测试与验收

自动化测试覆盖：

- 匿名解析仍不传 Cookie。
- 有托管 Cookie 时，探测、视频下载和音频下载均使用该文件。
- 导入时只保留抖音域，拒绝无效、空白、过大和无抖音条目的文件。
- 状态查询不泄露内容，删除后解析器立即恢复匿名模式。
- `LOGIN_REQUIRED` 页面显示导入入口，上传成功会重试原输入。
- 完整离线测试套件继续通过。

人工验收使用用户提供的 `<用户桌面>/douyin-cookies.txt` 和目标链接 `https://v.douyin.com/UjTfXZXY1W8/`。验收只确认元数据可解析，不输出或提交 Cookie 内容。Windows 需要完成桌面应用实际验证；macOS 由 GitHub Actions 构建，首版继续标记为预发布，直到真机验证完成。
