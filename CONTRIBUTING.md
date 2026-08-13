# 贡献指南

感谢参与 VIDPARSE。

1. Fork 仓库并创建功能分支。
2. 创建 Python 3.11+ 虚拟环境，执行 `python -m pip install -e ".[dev]"`。
3. 为行为改动先添加失败测试，再实现最小修复。
4. 运行 `.venv\Scripts\python.exe -m pytest -m "not live" -q`。
5. 不提交 Cookie、视频、数据库、模型、日志、`.venv`、`dist` 或 `build`。
6. 提交 Pull Request 时说明用户可见变化和测试结果。

桌面功能请分别在 Windows 与 macOS 验证；Windows 不能交叉构建 macOS 应用。
