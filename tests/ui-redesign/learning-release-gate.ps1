[CmdletBinding()]param([Parameter(Mandatory)][ValidateSet('build','source','desktop','regression','new-source','new-desktop')][string]$Gate,[string]$CacheRoot,[string]$WorkRoot)
$ErrorActionPreference='Stop';$root=(Resolve-Path (Join-Path $PSScriptRoot '../..')).Path;Set-Location -LiteralPath $root
$env:NODE_PATH=Join-Path $root 'tests/ui-redesign/node_modules'
$qa=(Resolve-Path -LiteralPath $env:ACADEMY_QA).Path;if($qa -eq [IO.Path]::GetPathRoot($qa) -or $qa.StartsWith($root,[StringComparison]::OrdinalIgnoreCase)){throw 'Only external disposable QA folders'}
$rev=(git rev-parse HEAD).Trim();$out=Join-Path $qa "report/gates/$rev";New-Item -ItemType Directory -Force -Path $out|Out-Null
$log=Join-Path $out "$Gate.log";$receipt=Join-Path $out "$Gate.json";$started=(Get-Date).ToUniversalTime().ToString('o');$steps=[Collections.Generic.List[object]]::new()
function Mark([string]$state){[ordered]@{commit=$rev;gate=$Gate;state=$state;started=$started;checked=(Get-Date).ToUniversalTime().ToString('o');steps=@($steps)}|ConvertTo-Json -Depth 6|Set-Content -LiteralPath $receipt -Encoding utf8NoBOM}
function Step([string]$name,[scriptblock]$job){$startedStep=Get-Date; "== $name =="|Out-File -LiteralPath $log -Append; & $job *>>$log;$code=$LASTEXITCODE;$steps.Add(@{name=$name;exit=$code;seconds=[int]((Get-Date)-$startedStep).TotalSeconds});Mark running;if($code -ne 0){throw "$name exit $code"} }
function Targeted([bool]$desktop){[string[]]$extra=@();if($desktop){$extra=@('--native')};foreach($t in 'onboarding-experience','curriculum-journey','puzzle-journey','decision-journey','lesson-variation','play-journey','growth-works','learning-details','personas','study-calendar'){if(Test-Path "tests/ui-redesign/$t.cjs"){Step $t {node "tests/ui-redesign/$t.cjs" @extra}}}}
Mark running
try{
 if($Gate -eq 'build'){
  $v=(Get-Content VERSION -Raw).Trim();if(!$CacheRoot -or !$WorkRoot){throw 'Supply explicit cache and work paths'}
  Step 'official Windows build' {pwsh -NoProfile -File scripts/build-windows.ps1 -CacheRoot $CacheRoot -WorkRoot $WorkRoot}
  $zip=Join-Path $root "desktop/dist/chess-coach-$v-windows-x64-portable.zip";$h=(Get-FileHash $zip -Algorithm SHA256).Hash.ToLowerInvariant()
  if(((Get-Content -LiteralPath ($zip+'.sha256') -Raw).Trim() -split '\s+')[0] -ne $h){throw 'ZIP SHA mismatch'}
  $dest=Join-Path $qa ('delivery-'+$rev.Substring(0,9));if(Test-Path $dest){throw 'Refusing to overwrite an earlier extraction'};[IO.Compression.ZipFile]::ExtractToDirectory($zip,$dest)
  $exe=Join-Path $dest 'Chess Coach/Chess Coach.exe';if(!(Test-Path -LiteralPath $exe)){throw 'No packaged Electron executable'}
  $marker=@{commit=$rev;version=$v;zip=$zip;sha256=$h;bytes=(Get-Item $zip).Length;app=(Split-Path -Parent $exe)};$marker|ConvertTo-Json|Set-Content -LiteralPath (Join-Path $out 'package.json') -Encoding utf8NoBOM
 }elseif($Gate -eq 'regression'){Step 'entire pytest and Node' {node tests/ui-redesign/regression.cjs}}
 elseif($Gate -eq 'source'){Step 'all original actual browser suites' {node tests/ui-redesign/verify.cjs --web}}
 elseif($Gate -eq 'new-source'){Targeted $false}
 else{$manifest=Get-Content -LiteralPath (Join-Path $out 'package.json') -Raw|ConvertFrom-Json;if($manifest.commit -ne $rev){throw 'Code and artifact mismatched'};$env:ACADEMY_DESKTOP=$manifest.app
  if($Gate -eq 'new-desktop'){Targeted $true}else{Step 'all original actual Electron suites' {node tests/ui-redesign/verify.cjs --native}}
 }
 Mark passed
}catch{($_.Exception.Message -replace '[\r\n]',' ')|Out-File -LiteralPath $log -Append;Mark failed;exit 1}
