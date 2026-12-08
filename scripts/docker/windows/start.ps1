param(
    [switch]$Build,
    [string]$EnvFile = $env:DT_ENV_FILE
)

$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'common.ps1')
$previousEnvFile = $env:DT_ENV_FILE
$env:DT_ENV_FILE = $EnvFile

try {
    & docker @composeArgs config --quiet
    if ($LASTEXITCODE -ne 0) { throw 'Invalid DT Demo Compose configuration.' }
    if ($Build) {
        & docker @composeArgs build dt-demo
        if ($LASTEXITCODE -ne 0) { throw 'DT Demo image build failed.' }
    }
    & docker @composeArgs up -d --no-build --force-recreate --wait --wait-timeout 30 dt-demo
    if ($LASTEXITCODE -ne 0) {
        & docker @composeArgs logs --tail 50 dt-demo
        throw 'DT Demo failed to start.'
    }
    & docker @composeArgs ps dt-demo
    if ($LASTEXITCODE -ne 0) { throw 'Could not read DT Demo container status.' }
} finally {
    $env:DT_ENV_FILE = $previousEnvFile
}
