$projectRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '../../..')).Path
if (-not $EnvFile) {
    $EnvFile = Join-Path $projectRoot '.env'
}
if (-not (Test-Path -LiteralPath $EnvFile -PathType Leaf)) {
    throw "Missing environment file $EnvFile. Copy .env.example and configure it first."
}
$EnvFile = (Resolve-Path -LiteralPath $EnvFile).Path
$composeDir = Join-Path $projectRoot 'docker/dt-demo'
$composeArgs = @(
    'compose', '--env-file', $EnvFile,
    '-f', (Join-Path $composeDir 'compose.yaml'),
    '-f', (Join-Path $composeDir 'compose.windows.yaml')
)
