$ErrorActionPreference = 'Stop'
$project = (Split-Path -Parent $PSScriptRoot).Replace('\','/')
$linuxProject = & wsl -d F450-SITL -u root -- wslpath -u $project
if ($LASTEXITCODE -ne 0) {exit $LASTEXITCODE}
& wsl -d F450-SITL -u root --cd $linuxProject.Trim() -- python3 v3/suite.py
exit $LASTEXITCODE
