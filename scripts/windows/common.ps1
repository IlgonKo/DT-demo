$projectRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '../..')).Path
$python = Join-Path $projectRoot '.venv\Scripts\python.exe'

$settings = @{ host = $env:DT_HMI_BIND_HOST; port = $env:DT_HMI_PORT }
if ((-not $BindHost -or -not $Port) -and (Test-Path -LiteralPath $python -PathType Leaf)) {
    $envPath = Join-Path $projectRoot '.env'
    $settingsJson = & $python -c @'
import json
import os
import sys
from dotenv import load_dotenv

load_dotenv(sys.argv[1], encoding='utf-8-sig')
print(json.dumps({'host': os.getenv('DT_HMI_BIND_HOST'), 'port': os.getenv('DT_HMI_PORT')}))
'@ $envPath
    if ($LASTEXITCODE -ne 0) { throw "Could not read HMI settings from $envPath." }
    $settings = $settingsJson | ConvertFrom-Json
}

if (-not $BindHost) {
    $BindHost = if ($settings.host) { $settings.host } else { '127.0.0.1' }
}
if (-not $Port) {
    $Port = 8000
    if ($settings.port) {
        $configuredPort = 0
        if (-not [int]::TryParse($settings.port, [ref]$configuredPort) -or
            $configuredPort -lt 1 -or $configuredPort -gt 65535) {
            throw 'DT_HMI_PORT must be an integer between 1 and 65535.'
        }
        $Port = $configuredPort
    }
}
