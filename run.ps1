$ErrorActionPreference = "Stop"
$python = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"

if (-not (Test-Path -LiteralPath $python)) {
    throw "未找到 .venv，请先创建虚拟环境并安装项目依赖。"
}

& $python -m uvicorn app.main:app --host 127.0.0.1 --port 8001
