param([int]$Port = 8083)
$ErrorActionPreference = 'Stop'
$previewUrl = "http://127.0.0.1:$Port/__app-preview"
try {
    $existingPreview = Invoke-WebRequest -Uri $previewUrl -UseBasicParsing -TimeoutSec 2
    if ($existingPreview.Content -like '*<title>영양제.kr 앱 화면 검수</title>*') {
        Start-Process $previewUrl
        exit 0
    }
} catch { # 실행 중인 미리보기가 없으면 아래에서 서버를 시작한다.
}
$projectDir = Split-Path -Parent $PSScriptRoot
$candidates = @((Join-Path $projectDir '.venv\Scripts\python.exe'))
$pythonCommand = Get-Command python.exe -ErrorAction SilentlyContinue
if ($pythonCommand -and $pythonCommand.Source -notlike '*WindowsApps*') { $candidates += $pythonCommand.Source }
$candidates += Get-ChildItem -Path "$env:LOCALAPPDATA\Python\pythoncore-*\python.exe", "$env:LOCALAPPDATA\Programs\Python\Python*\python.exe" -ErrorAction SilentlyContinue | Select-Object -ExpandProperty FullName
$previewPython = $candidates | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
if (-not $previewPython) { throw 'Python 3를 찾지 못했습니다. 설치 후 다시 실행해 주세요.' }
$env:PYTHONUTF8 = '1'
$env:PYTHONIOENCODING = 'utf-8'
Set-Location -LiteralPath $projectDir
& $previewPython scripts/preview_app.py --port $Port --open
exit $LASTEXITCODE
