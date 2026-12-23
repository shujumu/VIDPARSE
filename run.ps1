$ErrorActionPreference = "Stop"
$python = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
$hostName = if ($env:APP_HOST) { $env:APP_HOST } else { "127.0.0.1" }
$port = if ($env:APP_PORT) { $env:APP_PORT } else { "8001" }
$url = "http://${hostName}:$port"

if (-not (Test-Path -LiteralPath $python)) {
    throw ".venv was not found. Create it and install project dependencies first."
}

$browserJob = Start-Job -ScriptBlock {
    param($targetUrl)
    $deadline = [DateTime]::UtcNow.AddSeconds(30)
    do {
        try {
            $health = Invoke-RestMethod -Uri "$targetUrl/health" -TimeoutSec 2
            if ($health.status -eq "ok") { break }
        }
        catch { }
        Start-Sleep -Milliseconds 300
    } while ([DateTime]::UtcNow -lt $deadline)
    if ($health.status -ne "ok") { return }
    $startInfo = New-Object System.Diagnostics.ProcessStartInfo
    $startInfo.FileName = $targetUrl
    $startInfo.UseShellExecute = $true
    [System.Diagnostics.Process]::Start($startInfo) | Out-Null
} -ArgumentList $url

try {
    & $python -m uvicorn app.main:app --app-dir $PSScriptRoot --host $hostName --port $port
    exit $LASTEXITCODE
}
finally {
    Remove-Job -Job $browserJob -Force -ErrorAction SilentlyContinue
}
