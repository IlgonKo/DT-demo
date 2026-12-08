param(
    [string]$BindHost,
    [ValidateRange(1, 65535)]
    [int]$Port,
    [switch]$Restart
)

$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'common.ps1')
if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
    throw "Missing $python. Create .venv and install requirements.txt first."
}

if ($Restart) {
    & (Join-Path $PSScriptRoot 'stop.ps1') -BindHost $BindHost -Port $Port
}

Push-Location -LiteralPath $projectRoot
try {
    & $python -m uvicorn orchestrator.app:app --host $BindHost --port $Port
    exit $LASTEXITCODE
} finally {
    Pop-Location
}
