param([string]$EnvFile = $env:DT_ENV_FILE)

& (Join-Path $PSScriptRoot 'start.ps1') -Build -EnvFile $EnvFile
