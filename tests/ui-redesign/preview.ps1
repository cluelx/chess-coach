#Requires -Version 7.0
<#
  Start the current worktree through its unmodified run.py. Test/preview only:
  no user credentials, no connection to a pre-existing process or learner DB.
  Ctrl+C stops only the process this script launched.
#>
[CmdletBinding()]
param(
  [ValidateRange(1024,65535)] [int] $Port = 18765,
  [string] $Python = $env:ACADEMY_PYTHON,
  [string] $PortableRoot = $env:ACADEMY_DESKTOP,
  [switch] $Smoke
)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..\..')).Path
$original = Join-Path (Split-Path -Parent $root) 'chess-coach'
if (-not $Python) {
  foreach ($candidate in @("$root\sdk-demo\.venv\Scripts\python.exe","$original\sdk-demo\.venv\Scripts\python.exe")) {
    if (Test-Path -LiteralPath $candidate -PathType Leaf) { $Python = $candidate; break }
  }
}
if (-not $Python) { $Python = (Get-Command python.exe -ErrorAction Stop).Source }
$homeDir = if ($Smoke) {
  Join-Path ([IO.Path]::GetTempPath()) ('cc-v2-screencheck-'+[Guid]::NewGuid().ToString('N'))
} else {
  Join-Path ([Environment]::GetFolderPath('LocalApplicationData')) 'ChessCoach-PrivateAcademy\preview-v2'
}
[void][IO.Directory]::CreateDirectory("$homeDir\data")
$db = Join-Path $homeDir 'chess_coach.db'
if (-not (Test-Path -LiteralPath $db)) {
  [IO.File]::Copy("$root\desktop-resources\seed\chess_coach.db",$db,$false)
}
$base = "http://127.0.0.1:$Port"
$start = [Diagnostics.ProcessStartInfo]::new()
$start.FileName=(Resolve-Path -LiteralPath $Python).Path
$start.WorkingDirectory=$root
$start.CreateNoWindow=$true
$start.UseShellExecute=$false
foreach ($arg in @('-B','run.py')) { $start.ArgumentList.Add($arg) }
foreach ($k in @($start.Environment.Keys)) {
  if ($k -match '^(CHESS_COACH_|CODEBUDDY_|OPENAI_|ANTHROPIC_|DEEPSEEK_|ELECTRON_|FENSHOT_MODEL|HF_TOKEN|GH_TOKEN|GITHUB_TOKEN)') { [void]$start.Environment.Remove($k) }
}
$vars=@{
  HOME=$homeDir; USERPROFILE=$homeDir; APPDATA=$homeDir; LOCALAPPDATA=$homeDir
  PYTHONUTF8='1'; PYTHONDONTWRITEBYTECODE='1'; CHESS_COACH_NO_BROWSER='1'; HF_HUB_OFFLINE='1'
  CHESS_COACH_HOME=$homeDir; CHESS_COACH_DB_PATH=$db; CHESS_COACH_DATA_DIR="$homeDir\data"
  CHESS_COACH_PORT="$Port"; CHESS_COACH_LOG_DIR="$homeDir\logs"; CHESS_COACH_KNOWLEDGE_DIR="$homeDir\knowledge"
  CHESS_COACH_MODELS_DIR="$homeDir\models"; CHESS_COACH_BUNDLED_MODELS_DIR="$root\models"
}
if ($PortableRoot) {
  $res=Join-Path (Resolve-Path -LiteralPath $PortableRoot).Path 'resources'
  $vendor=Join-Path $res 'backend\_internal\vendor'
  foreach ($f in @("$res\engine\stockfish.exe","$res\knowledge\chess_kb_collection.zip","$vendor\whisper-tiny\model.bin","$vendor\ffmpeg\bin\ffmpeg.exe")) {
    if (-not (Test-Path -LiteralPath $f -PathType Leaf)) { throw "预览资源不完整，请选解压后的 Chess Coach 文件夹：$f" }
  }
  $vars.CHESS_COACH_ENGINE_DIR="$res\engine"
  $vars.CHESS_COACH_KB_ARCHIVE="$res\knowledge\chess_kb_collection.zip"
  $vars.CHESS_COACH_WHISPER_MODEL="$vendor\whisper-tiny"
  $vars.IMAGEIO_FFMPEG_EXE="$vendor\ffmpeg\bin\ffmpeg.exe"
} else {
  $vars.CHESS_COACH_ENGINE_DIR="$root\engine\stockfish"
  Write-Warning '未指定本版 ZIP 解压目录，将使用现有源码环境；缺少离线语音等资源时，请传 -PortableRoot。'
}
foreach ($entry in $vars.GetEnumerator()) { $start.Environment[$entry.Key]=$entry.Value }
$probe=[Net.Sockets.TcpListener]::new([Net.IPAddress]::Loopback,$Port)
try { $probe.Start() } catch { throw "本机端口 $Port 已被使用，请指定 -Port 18766；不会关闭已有服务。" }
finally { $probe.Stop() }
$proc=[Diagnostics.Process]::Start($start)
try {
  $ok=$null
  for ($i=0; $i -lt 160 -and -not $proc.HasExited; $i++) {
    try { $ok=Invoke-RestMethod -Uri "$base/api/health" -NoProxy -TimeoutSec 2; if ($ok) { break } }
    catch { Start-Sleep -Milliseconds 180 }
  }
  if ($proc.HasExited -or -not $ok) { throw 'run.py 未能启动，请检查本机 Python 环境和独立端口。' }
  if ((Invoke-WebRequest "$base/" -NoProxy).Content -notmatch 'academy-rail') { throw '入口不是私人棋院版本。' }
  foreach ($asset in @('academy/board.css','academy/ui.js','academy/studio.js','first-game/player.js','favicon.svg')) {
    $r=Invoke-WebRequest "$base/static/$asset" -NoProxy
    if ($r.StatusCode -ne 200 -or $r.RawContentLength -lt 1) { throw "未读到资源 $asset" }
  }
  Write-Host "Chess Coach · 私人棋院  |  $base/#/home"
  Write-Host "隔离题库：$($ok.puzzles)  ·  引擎：$($ok.engine)  ·  扩展资源：$([bool]$PortableRoot)"
  if ($Smoke) {
    if ($ok.puzzles -ne 34745 -or -not $ok.engine) { throw '健康检查不符合本机验收基线。' }
    Write-Host 'Smoke PASS：入口、静态资源、题库、引擎。'
  } else {
    Write-Host "预览档案：$homeDir"
    Write-Host '请在浏览器打开以上地址。按 Ctrl+C 停止。'
    while (-not $proc.WaitForExit(500)) {}
  }
} finally {
  if (-not $proc.HasExited) { $proc.Kill($true); [void]$proc.WaitForExit(5000) }
  $proc.Dispose()
}
