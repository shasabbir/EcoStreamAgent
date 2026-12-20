[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'
$repo = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
Set-Location -LiteralPath $repo
$study = Join-Path $repo 'artifacts/raw/gemma-study-20261211/secondary-testbed'
$readyPath = Join-Path $study 'testbed-ready.json'
$provisionPid = Join-Path $study 'provision.pid'
while (-not (Test-Path -LiteralPath $readyPath)) {
    if (-not (Test-Path -LiteralPath $provisionPid)) { throw 'The second testbed has no provisioning process.' }
    $idValue = [int](Get-Content -LiteralPath $provisionPid)
    $provision = Get-CimInstance Win32_Process -Filter "ProcessId = $idValue"
    if ($provision.CommandLine -notmatch 'start-second-testbed\.ps1') {
        throw 'The second testbed provisioning process exited before it was ready.'
    }
    Start-Sleep -Seconds 5
}

function Read-SmokeSummary([string]$Evidence) {
    $root = (Resolve-Path -LiteralPath $Evidence).Path
    $smokeRoot = (Resolve-Path -LiteralPath (Join-Path $study 'smoke')).Path
    if ((Split-Path -Parent $root) -ne $smokeRoot) { throw 'Smoke evidence is outside its output directory.' }
    $index = Get-Content -LiteralPath (Join-Path $root 'sha256.json') -Raw | ConvertFrom-Json -AsHashtable
    foreach ($required in @('manifest.json', 'summary.json', 'offered.csv', 'source.csv', 'sink.csv')) {
        if (-not $index.Contains($required)) { throw "Missing smoke evidence: $required" }
    }
    foreach ($relative in $index.Keys) {
        $path = (Resolve-Path -LiteralPath (Join-Path $root $relative)).Path
        if (-not $path.StartsWith("$root$([IO.Path]::DirectorySeparatorChar)", [StringComparison]::OrdinalIgnoreCase) -or
            (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash -ne $index[$relative]) {
            throw "Smoke evidence failed hash verification: $relative"
        }
    }
    return Get-Content -LiteralPath (Join-Path $root 'summary.json') -Raw | ConvertFrom-Json
}

$lock = [IO.File]::Open((Join-Path $study '.smoke.lock'), 'OpenOrCreate', 'ReadWrite', 'None')
try {
    $ready = Get-Content -LiteralPath $readyPath -Raw | ConvertFrom-Json
    if ($ready.context -ne 'k3d-ecostream-lane-b' -or $ready.prometheus -ne 'http://127.0.0.1:19092') {
        throw 'The smoke check must target the second testbed.'
    }
    Invoke-RestMethod "$($ready.prometheus)/-/ready" -TimeoutSec 5 | Out-Null
    $summaryPath = Join-Path $study 'smoke-result.json'
    if (Test-Path -LiteralPath $summaryPath) {
        $previous = Get-Content -LiteralPath $summaryPath -Raw | ConvertFrom-Json
        if ($previous.result -eq 'check_pass') {
            $verified = Read-SmokeSummary $previous.evidence
            if ($verified.result -ne 'check_pass' -or $verified.oracle.status -ne 'pass') {
                throw 'The verification receipt and the smoke summary disagree.'
            }
            Write-Output 'The second testbed already has a passing end-to-end smoke check.'
            return
        }
    }

    function Get-PrimaryEpisode {
        & wsl.exe -d EcoStreamUbuntu -- kubectl --context k3d-ecostream -n ecostream get lease `
            ecostream-active-episode --ignore-not-found -o 'jsonpath={.spec.holderIdentity}'
        if ($LASTEXITCODE -ne 0) { throw 'Could not read the primary testbed lease.' }
    }

    $startedAt = Get-Date -Format o
    $primaryBefore = Get-PrimaryEpisode
    $name = 'ec-' + [guid]::NewGuid().ToString('N').Substring(0, 16)
    $output = Join-Path $study "smoke/$name"
    $log = Join-Path $study "smoke-$name.out.log"
    & ./.venv/Scripts/python.exe -m ecostream.cli check --query aggregation --context $ready.context `
        --prometheus $ready.prometheus --image $ready.workload_image --output $output | Set-Content -LiteralPath $log
    $exitCode = $LASTEXITCODE
    $primaryAfter = Get-PrimaryEpisode
    $summary = Read-SmokeSummary $output
    $record = [ordered]@{
        started_at = $startedAt
        finished_at = Get-Date -Format o
        primary_episode_at_start = $primaryBefore
        primary_episode_at_finish = $primaryAfter
        context = $ready.context
        result = $summary.result
        oracle = $summary.oracle
        evidence = $output
    }
    [IO.File]::WriteAllText($summaryPath, ($record | ConvertTo-Json -Depth 6))
    if ($exitCode -ne 0 -or $summary.result -ne 'check_pass' -or $summary.oracle.status -ne 'pass') {
        throw "Second testbed smoke check failed. Evidence: $output"
    }
    Write-Output "Second testbed smoke check passed. Evidence: $output"
} finally {
    $lock.Dispose()
}
