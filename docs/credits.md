# 组件与素材说明

VIDPARSE 原创代码采用 [MIT License](../LICENSE)。第三方组件沿用各自许可。下面的链接用于核对来源，不表示这些项目或平台提供官方背书。

## 解析与媒体处理

- [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk) 采用 MIT 许可。使用其本机标准输入输出传输、工具和资源声明及测试客户端。调用方式见 [官方 SDK 文档](https://py.sdk.modelcontextprotocol.io/)。

- [yt-dlp](https://github.com/yt-dlp/yt-dlp#licensing) 使用 Python 包及其内置平台解析器。项目主体采用 Unlicense，打包时的其他依赖各有独立许可。
- [FFmpeg](https://ffmpeg.org/legal.html) 用于合并、音频提取和本地缩略图。Windows 版使用 [imageio-ffmpeg](https://github.com/imageio/imageio-ffmpeg) 提供的独立可执行文件。本次构建中运行 `ffmpeg -L` 显示 GPL 第 3 版或后续版本，详见 [GNU 通用公共许可证](https://www.gnu.org/licenses/gpl-3.0.html)。公开分发前须核对实际二进制、对应源代码和第三方再分发义务。
- [faster-whisper](https://github.com/SYSTRAN/faster-whisper) 在本机识别语音。安装包中不含模型权重。模型使用条件以选用模型的说明为准。
- 本地服务采用 [FastAPI](https://github.com/fastapi/fastapi)、[Uvicorn](https://github.com/Kludex/uvicorn) 和 SQLite，桌面版使用 [pywebview](https://github.com/r0x0r/pywebview) 与 [PyInstaller](https://pyinstaller.org/en/stable/license.html)。

## 公开分享链接调研

以下项目用于核对公开链接形态、页面结构和媒体格式。VIDPARSE 自行实现适配，没有打包其源码，没有接入第三方解析站。

- [TikTokDownloader](https://github.com/JoeanAmier/TikTokDownloader) 和 [XHS-Downloader](https://github.com/JoeanAmier/XHS-Downloader) 涵盖抖音与小红书的分享链接和作品类型。两个项目均采用 GPL-3.0。
- [MediaGet](https://github.com/hotier/MediaGet) 采用 MIT 许可，参考了电脑端与移动端公开分享页面的数据组织方式。
- [redvid](https://github.com/elmoiv/redvid) 用于了解 Reddit 站内视频清单和独立音轨。许可按仓库中的 [LICENSE](https://github.com/elmoiv/redvid/blob/master/LICENSE) 记为 GPL-3.0。
- Vimeo 链接范围参见[官方文件链接说明](https://help.vimeo.com/hc/en-us/articles/12426150952593-How-to-access-my-video-s-direct-links)和[下载权限说明](https://help.vimeo.com/hc/en-us/articles/12426502581265-How-to-download-a-video-on-Vimeo)。

## 界面

- 首页胶片由内置生图工具生成并转换成 WebP 和备用 JPEG，页面品牌、空状态和功能图标以本地矢量图形呈现。
- 平台图标使用 [Simple Icons 16.41.0](https://github.com/simple-icons/simple-icons/tree/16.41.0) 的矢量路径，按布局调整颜色与尺寸。参见[图标集许可](https://github.com/simple-icons/simple-icons/blob/16.41.0/LICENSE.md)与[品牌免责声明](https://github.com/simple-icons/simple-icons/blob/16.41.0/DISCLAIMER.md)。平台名称和标识属于各自权利人，仅用于识别链接来源。
- [cobalt](https://cobalt.tools/) 仅用作交互调研。应用没有接入该站的公共接口，也没有复用该站源码或图像。
