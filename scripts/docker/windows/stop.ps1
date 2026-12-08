param([string]$EnvFile = $env:DT_ENV_FILE)

$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'common.ps1')
$previousEnvFile = $env:DT_ENV_FILE
$env:DT_ENV_FILE = $EnvFile

try {
    & docker @composeArgs stop dt-demo
    if ($LASTEXITCODE -ne 0) { throw 'Could not stop the DT Demo container.' }
} finally {
    $env:DT_ENV_FILE = $previousEnvFile
}
