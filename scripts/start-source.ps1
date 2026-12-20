$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
$python = Join-Path (Get-Location) '.venv\Scripts\python.exe'
if (!(Test-Path -LiteralPath $python)) {
    if (Get-Command py -ErrorAction SilentlyContinue) {
        & py -3.11 -m venv .venv
    } elseif (Get-Command python -ErrorAction SilentlyContinue) {
        & python -m venv .venv
    } else {
        throw 'Install Python 3.11 x64 from python.org, then run start.cmd again.'
    }
    if ($LASTEXITCODE -ne 0) { throw 'Creating Python environment failed. Install Python 3.11 x64.' }
}
& $python -c "import sys,struct; assert sys.version_info[:2] == (3,11) and struct.calcsize('P') == 8, 'Python 3.11 x64 is required'"
if ($LASTEXITCODE -ne 0) { throw 'Use Python 3.11 x64 for this source launcher.' }
$stamp = Join-Path (Split-Path $python -Parent) 'chess-coach-requirements.sha256'
$hash = (Get-FileHash -LiteralPath requirements.txt -Algorithm SHA256).Hash
if (!(Test-Path $stamp) -or (Get-Content $stamp -Raw).Trim() -ne $hash) {
    & $python -m pip install -r requirements.txt
    if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed. Check network and run start.cmd again.' }
    Set-Content -LiteralPath $stamp -Value $hash -Encoding ascii
}
& $python scripts/bootstrap_source.py
if ($LASTEXITCODE -ne 0) { throw 'Resource preparation failed. Existing data is preserved. Run again to retry.' }
& $python run.py
if ($LASTEXITCODE -ne 0) { throw 'Application exited with an error.' }
