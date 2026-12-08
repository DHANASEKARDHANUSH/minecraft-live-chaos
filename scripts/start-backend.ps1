$ErrorActionPreference = 'Stop'
$backendDir = Join-Path $PSScriptRoot '..\backend' | Resolve-Path
Set-Location $backendDir
if (-not (Test-Path '.venv\Scripts\mlc-backend.exe')) {
    py -3.12 -m venv .venv
    .\.venv\Scripts\python.exe -m pip install -e .
}
& .\.venv\Scripts\mlc-backend.exe run
