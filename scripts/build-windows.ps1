[CmdletBinding()]
param(
  [string]$Python = '3.12.13',
  [string]$CacheRoot = '',
  [string]$WorkRoot = ''
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
if (-not $IsWindows -or -not [Environment]::Is64BitOperatingSystem) {
  throw 'Build with PowerShell 7 on Windows x64.'
}
$root = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
if (-not $WorkRoot) { $WorkRoot = Join-Path ([IO.Path]::GetTempPath()) 'ChessCoachBuild' }
if (-not $CacheRoot) { $CacheRoot = Join-Path $WorkRoot 'cache' }
$cache = [IO.Path]::GetFullPath($CacheRoot)
$work = [IO.Path]::GetFullPath($WorkRoot)
$desktop = Join-Path $work 'desktop'
$resources = Join-Path $work 'resources'
$buildTemp = Join-Path $work 'temp'
$dist = Join-Path $root 'desktop/dist'
$env:UV_CACHE_DIR = Join-Path $cache 'uv'
$env:UV_LINK_MODE = 'copy'
$env:ELECTRON_BUILDER_CACHE = Join-Path $cache 'electron-builder'
$env:npm_config_cache = Join-Path $cache 'npm'
$env:PYINSTALLER_CONFIG_DIR = Join-Path $cache 'pyinstaller'
$env:PYTHONUTF8 = '1'
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:CSC_IDENTITY_AUTO_DISCOVERY = 'false'
$env:TEMP = $buildTemp
$env:TMP = $buildTemp
$env:CHESS_COACH_BUILD_EDITION = 'full'
$env:CHESS_COACH_BUILD_ASSETS = Join-Path $cache 'assets'
$env:CHESS_COACH_BUILD_FFMPEG = Join-Path $resources 'ffmpeg'
New-Item -ItemType Directory -Force -Path $desktop,$resources,$buildTemp,$cache,$dist | Out-Null

function Invoke-BuildStep([string]$Name, [scriptblock]$Action) {
  Write-Host "== $Name =="
  & $Action
  if ($LASTEXITCODE -ne 0) { throw "$Name failed (exit $LASTEXITCODE)" }
}

Push-Location $root
try {
  Get-Command uv,node,npm.cmd,curl.exe | Out-Null
  $version = (Get-Content -LiteralPath VERSION -Raw).Trim()
  $pkg = Get-Content -LiteralPath 'desktop/package.json' -Raw | ConvertFrom-Json
  $lock = Get-Content -LiteralPath 'desktop/package-lock.json' -Raw | ConvertFrom-Json -AsHashtable
  if ($version -notmatch '^\d+\.\d+\.\d+$' -or $pkg.version -ne $version -or $lock.version -ne $version) {
    throw 'VERSION, desktop/package.json and desktop/package-lock.json must have the same version.'
  }

  $venv = Join-Path $work 'python'
  $py = Join-Path $venv 'Scripts/python.exe'
  if (-not (Test-Path -LiteralPath $py)) {
    Invoke-BuildStep 'Create isolated Python build environment' { uv venv --python $Python $venv }
  }
  Invoke-BuildStep 'Validate Python 3.12 x64' {
    & $py -B -c "import platform,sys; assert sys.version_info[:2]==(3,12) and platform.machine().lower()=='amd64'; print(sys.version)"
  }
  Invoke-BuildStep 'Synchronize hashed Python dependencies' {
    uv pip sync --python $py --only-binary ':all:' --require-hashes desktop/locks/win-x64-full.txt
  }
  Invoke-BuildStep 'Prepare pinned public openings, Whisper and FFmpeg' {
    & $py -B scripts/prepare_desktop_assets.py --cache-root $env:CHESS_COACH_BUILD_ASSETS `
      --ffmpeg-output $env:CHESS_COACH_BUILD_FFMPEG --knowledge-output (Join-Path $resources 'knowledge')
  }
  $engineDir = Join-Path $resources 'engine'
  $engine = Join-Path $engineDir 'stockfish.exe'
  $engineSource = Join-Path $engineDir 'stockfish-source.zip'
  $engineHash = '9bde420202717ce083412027fbfb8c5c935b537591d712be8a8a8bae92f6e8d6'
  if (-not (Test-Path -LiteralPath $engine) -or (Get-FileHash -LiteralPath $engine).Hash -ne $engineHash -or
      -not (Test-Path -LiteralPath $engineSource) -or -not (Test-Path -LiteralPath (Join-Path $engineDir 'STOCKFISH_NOTICE.txt'))) {
    Invoke-BuildStep 'Acquire official Stockfish and source' {
      & $py -B scripts/fetch_engine.py --platform win --arch x64 --version sf_18 `
        --sha256 '40cc975817e7eee270b03f354810d20956df565420d320f6dd37d454dc81a139' --output $engineDir
    }
  }
  if ((Get-FileHash -LiteralPath $engine).Hash -ne $engineHash) {
    throw 'Stockfish runtime or source hash mismatch.'
  }
  $notices = Join-Path $resources 'notices'
  Invoke-BuildStep 'Collect dependency notices' { & $py -B scripts/desktop_notices.py --output $notices }
  Invoke-BuildStep 'Freeze current repository backend' {
    & $py -B -m PyInstaller desktop/chess_coach_backend.spec --noconfirm `
      --distpath (Join-Path $work 'frozen') --workpath (Join-Path $work 'pyinstaller')
  }

  foreach ($file in @('main.js', 'preload.js', 'package.json', 'package-lock.json')) {
    Copy-Item -LiteralPath (Join-Path $root "desktop/$file") -Destination $desktop -Force
  }
  $bundleDir = Join-Path $work 'bundle'
  $config = @{
    appId = 'com.cluelx.chesscoach.portable'
    productName = 'Chess Coach'
    extraMetadata = @{ coachPreview = $true; coachEdition = 'full' }
    directories = @{ output = $bundleDir }
    files = @('main.js', 'preload.js', 'package.json')
    extraResources = @(
      @{ from = (Join-Path $root 'THIRD_PARTY_NOTICES.md'); to = 'THIRD_PARTY_NOTICES.md' }
      @{ from = (Join-Path $work 'frozen/chess-coach-backend'); to = 'backend' }
      @{ from = (Join-Path $root 'models'); to = 'models'; filter = @('fenshot/current/**', 'fenshot/LICENSE') }
      @{ from = $engineDir; to = 'engine'; filter = @('stockfish.exe', 'GPLv3.txt', 'stockfish-source.zip', 'STOCKFISH_NOTICE.txt', 'engine.json') }
      @{ from = (Join-Path $resources 'knowledge'); to = 'knowledge'; filter = @('chess_kb_collection.zip') }
      @{ from = $notices; to = 'notices'; filter = @('python-dependencies.zip') }
      @{ from = (Join-Path $root 'desktop-resources/seed'); to = 'seed'; filter = @('chess_coach.db') }
    )
    win = @{ signAndEditExecutable = $false }
    electronDist = 'node_modules/electron/dist'
    npmRebuild = $false
    publish = $null
  }
  $config | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath (Join-Path $desktop 'build.json') -Encoding utf8NoBOM
  Push-Location $desktop
  try {
    Invoke-BuildStep 'Install pinned Electron packaging dependencies' { npm.cmd ci --ignore-scripts --prefer-offline --no-audit --no-fund }
    $electronVersion = $lock.packages['node_modules/electron'].version
    $runtimeFile = "electron-v$electronVersion-win32-x64.zip"
    $runtimeArchive = Join-Path $work $runtimeFile
    $runtimeHashes = Get-Content -LiteralPath 'node_modules/electron/checksums.json' -Raw | ConvertFrom-Json -AsHashtable
    $runtimeHash = $runtimeHashes[$runtimeFile]
    if ($runtimeHash -notmatch '^[a-f0-9]{64}$') { throw 'Missing upstream Electron checksum.' }
    if (-not (Test-Path -LiteralPath $runtimeArchive) -or (Get-FileHash -LiteralPath $runtimeArchive).Hash -ne $runtimeHash) {
      $download = "$runtimeArchive.partial"
      Invoke-BuildStep 'Download pinned Electron runtime' {
        curl.exe --fail --silent --show-error --location --retry 2 --max-time 240 --output $download `
          "https://github.com/electron/electron/releases/download/v$electronVersion/$runtimeFile"
      }
      if ((Get-FileHash -LiteralPath $download).Hash -ne $runtimeHash) { throw 'Electron ZIP hash mismatch.' }
      Move-Item -LiteralPath $download -Destination $runtimeArchive -Force
    }
    Write-Host '== Extract verified Electron runtime =='
    Expand-Archive -LiteralPath $runtimeArchive -DestinationPath 'node_modules/electron/dist' -Force
    Invoke-BuildStep 'Stage Windows x64 portable app' {
      & './node_modules/.bin/electron-builder.cmd' --config build.json --win --x64 --dir --publish never
    }
  } finally { Pop-Location }

  $archive = Join-Path $dist "chess-coach-$version-windows-x64-portable.zip"
  Invoke-BuildStep 'Verify and package the Windows ZIP' {
    & $py -B scripts/package_windows_zip.py --app (Join-Path $bundleDir 'win-unpacked') --output $archive
  }
  Write-Host "Windows ZIP: $archive"
} finally {
  Pop-Location
}

