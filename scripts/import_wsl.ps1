param(
    [Parameter(Mandatory=$true)][string]$Archive,
    [Parameter(Mandatory=$true)][string]$InstallDirectory,
    [string]$Distribution = 'F450-SITL'
)
$ErrorActionPreference = 'Stop'
$expected = '242cd8898b33ea806ef5f13b1076ed7c76f9f989d18384452f7166692438ff1a'
if ((Get-FileHash -LiteralPath $Archive -Algorithm SHA256).Hash.ToLower() -ne $expected) {
    throw 'Ubuntu Base 22.04.5 SHA256 mismatch'
}
$existing = (wsl --list --quiet) -replace "`0", ''
if ($existing.Trim() -contains $Distribution) { throw 'Distribution already exists; refusing overwrite' }
New-Item -ItemType Directory -Force -Path $InstallDirectory | Out-Null
wsl --import $Distribution $InstallDirectory $Archive --version 2
if ($LASTEXITCODE -ne 0) { throw 'WSL import failed' }
wsl -d $Distribution -u root -- touch /etc/f450-isolated
if ($LASTEXITCODE -ne 0) { throw 'Isolated marker creation failed' }
# Does not change default distro, .wslconfig, VPN, or any existing distro.
