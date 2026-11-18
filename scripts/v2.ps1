param(
  [ValidateSet('check','build','run','matrix','test','analyze','report','package')]
  [string]$Action = 'check',
  [string]$Experiment = 'nominal_r01',
  [switch]$RepeatAll
)
$ErrorActionPreference = 'Stop'
$projectPath = Split-Path -Parent $PSScriptRoot
$linuxPath = & wsl -d F450-SITL -u root -- wslpath -u $projectPath.Replace('\','/')
if ($LASTEXITCODE -ne 0) { throw 'F450-SITL path conversion failed' }
$linuxPath = $linuxPath.Trim()
$extraArgs = @()
if ($RepeatAll) { $extraArgs += '--repeat-all' }
& wsl -d F450-SITL -u root -- python3 "$linuxPath/tools/manage.py" $Action --experiment $Experiment @extraArgs
exit $LASTEXITCODE
