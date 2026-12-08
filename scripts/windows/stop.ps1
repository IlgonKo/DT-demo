param(
    [string]$BindHost,
    [ValidateRange(1, 65535)]
    [int]$Port
)

$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'common.ps1')
$pythonPath = [regex]::Escape($python)
$commandPattern = ('^(?:"{0}"|{0})\s+-m\s+uvicorn\s+orchestrator\.app:app(?:\s|$)' -f $pythonPath)
$processIds = @(Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue |
    Where-Object { $_.LocalAddress -eq $BindHost -or $_.LocalAddress -eq '0.0.0.0' -or $BindHost -eq '0.0.0.0' } |
    Select-Object -ExpandProperty OwningProcess -Unique)

if (-not $processIds) {
    Write-Output "DT Demo is not listening on ${BindHost}:$Port."
    return
}

foreach ($processId in $processIds) {
    $listener = Get-CimInstance Win32_Process -Filter "ProcessId=$processId"
    if ($listener.CommandLine -notmatch $commandPattern) {
        throw "Port $Port is used by a process outside this DT Demo checkout."
    }
}
foreach ($processId in $processIds) {
    Stop-Process -Id $processId
    Wait-Process -Id $processId -Timeout 5 -ErrorAction SilentlyContinue
}
Write-Output "DT Demo stopped on ${BindHost}:$Port."
