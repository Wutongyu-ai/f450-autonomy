$ErrorActionPreference = 'Stop'
Push-Location (Split-Path $PSScriptRoot -Parent)
try {
    python tools/test.py
    if ($LASTEXITCODE -ne 0) { throw 'Unit tests failed' }
    python tools/simulate.py --scenario all
    if ($LASTEXITCODE -ne 0) { throw 'Simulation checks failed' }
} finally { Pop-Location }
