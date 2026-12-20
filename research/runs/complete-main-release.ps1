[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'
$repo = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '../..')).Path
Set-Location -LiteralPath $repo
$campaign = Join-Path $repo 'artifacts/raw/gemma-study-20261211'
$progress = Join-Path $campaign 'progress'
$python = Join-Path $repo '.venv/Scripts/python.exe'
$preview = (Resolve-Path -LiteralPath 'tmp/main-runtime-preview/src').Path
$lock = [IO.File]::Open((Join-Path $progress '.main-release-completion.lock'), 'OpenOrCreate', 'ReadWrite', 'None')
try {
    $required = @(
        (Join-Path $campaign 'main-release-calibration-a/observed-checks.json'),
        (Join-Path $campaign 'main-release-calibration-b/observed-checks.json')
    )
    while (@($required | Where-Object { -not (Test-Path -LiteralPath $_) }).Count) {
        if (Test-Path -LiteralPath (Join-Path $campaign 'main/order.json')) {
            throw 'A main order already exists. Review its frozen assignment before continuing.'
        }
        Start-Sleep -Seconds 10
    }
    $previous = $env:PYTHONPATH
    try {
        $env:PYTHONPATH = $preview
        & $python research/runs/fit-main-release.py fit
        if ($LASTEXITCODE -ne 0) { throw 'The adaptive intervention model failed release validation.' }
    } finally {
        $env:PYTHONPATH = $previous
    }
    & $python research/runs/install-main-release.py activate
    if ($LASTEXITCODE -ne 0) { throw 'The candidate runtime or full-study freeze failed validation.' }
    $event = "$(Get-Date -Format o) The main intervention model and 612-run protocol passed freeze validation."
    Add-Content -LiteralPath (Join-Path $campaign 'lifecycle.log') -Value $event
    Write-Output $event
} finally {
    $lock.Dispose()
}
