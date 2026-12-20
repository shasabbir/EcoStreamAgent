[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'
$repo = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
Set-Location -LiteralPath $repo
$campaign = Join-Path $repo 'artifacts/raw/gemma-study-20261211'
$secondary = Join-Path $campaign 'secondary-testbed'
$directory = Join-Path $secondary 'paced-comparison'
$plan = Join-Path $directory 'plan'
$python = Join-Path $repo '.venv/Scripts/python.exe'
$image = 'ecostream/workloads:study-r3-idempotent'
$lanes = @{
    primary = @{context = 'k3d-ecostream'; prometheus = 'http://127.0.0.1:9090'}
    secondary = @{context = 'k3d-ecostream-lane-b'; prometheus = 'http://127.0.0.1:19092'}
}
New-Item -ItemType Directory -Force $directory | Out-Null

function Invoke-PacedCheck([string]$Lane, [string]$OutputRoot) {
    $target = $lanes[$Lane]
    New-Item -ItemType Directory -Force $OutputRoot | Out-Null
    return Start-Process -FilePath $python -ArgumentList @(
        '-m', 'ecostream.cli', 'run-plan', ('"{0}"' -f $plan), '--count', '1', '--resume',
        '--context', $target.context, '--prometheus', $target.prometheus, '--image', $image,
        '--output', ('"{0}"' -f $OutputRoot)
    ) -WorkingDirectory $repo -WindowStyle Hidden -RedirectStandardOutput (Join-Path $OutputRoot 'stdout.log') `
        -RedirectStandardError (Join-Path $OutputRoot 'stderr.log') -PassThru
}

function Read-PacedOutcome([string]$OutputRoot, [string]$Lane, [string]$Mode) {
    $episode = Join-Path $OutputRoot $runId
    $hashes = Get-Content -LiteralPath (Join-Path $episode 'sha256.json') -Raw | ConvertFrom-Json -AsHashtable
    foreach ($file in @('summary.json', 'manifest.json', 'decisions.json')) {
        $path = Join-Path $episode $file
        if ($file -eq 'decisions.json' -and -not (Test-Path -LiteralPath $path)) { continue }
        if ((Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash -ne $hashes[$file]) {
            throw "Sealed outcome verification failed for $path."
        }
    }
    $manifest = Get-Content -LiteralPath (Join-Path $episode 'manifest.json') -Raw | ConvertFrom-Json
    $summary = Get-Content -LiteralPath (Join-Path $episode 'summary.json') -Raw | ConvertFrom-Json
    $decisionsPath = Join-Path $episode 'decisions.json'
    $calls = @()
    if (Test-Path -LiteralPath $decisionsPath) {
        $decisions = Get-Content -LiteralPath $decisionsPath -Raw | ConvertFrom-Json
        $calls = @($decisions.provider_attempts | Where-Object { $_ })
    }
    return [ordered]@{
        lane = $Lane
        mode = $Mode
        started_at = [DateTimeOffset]$manifest.started_at
        finished_at = [DateTimeOffset]$manifest.finished_at
        result = $summary.result
        p99_ms = $summary.p99_eligible_latency_ms
        allocation_complete = $summary.resource_complete
        backlog_clearance_seconds = $summary.backlog_clearance_seconds
        oracle = $summary.oracle.status
        model_calls = @($calls | Select-Object status,elapsed_seconds)
        evidence = $episode
    }
}

function Test-PacedSeal([string]$Folder) {
    return Test-Path -LiteralPath (Join-Path $Folder "$runId/sha256.json")
}

$lock = [IO.File]::Open((Join-Path $directory '.comparison.lock'), 'OpenOrCreate', 'ReadWrite', 'None')
try {
    $smoke = Get-Content -LiteralPath (Join-Path $secondary 'smoke-result.json') -Raw | ConvertFrom-Json
    if ($smoke.result -ne 'check_pass') { throw 'The second testbed must pass its smoke check first.' }
    foreach ($lane in $lanes.Values) {
        Invoke-RestMethod "$($lane.prometheus)/-/ready" -TimeoutSec 5 | Out-Null
        $active = & wsl.exe -d EcoStreamUbuntu -- kubectl --context $lane.context -n ecostream `
            get lease ecostream-active-episode --ignore-not-found -o name
        if ($LASTEXITCODE -ne 0 -or $active) { throw "The paced comparison needs an idle cluster: $($lane.context)." }
    }
    if (-not (Test-Path -LiteralPath (Join-Path $plan 'order.json'))) {
        & $python -m ecostream.cli plan config/experiments/gemma-parallel-testbed-check.yaml `
            (Join-Path $campaign 'deadline-diagnostic-settings.yaml') $plan
        if ($LASTEXITCODE -ne 0) { throw 'Could not create the paced qualification plan.' }
    }
    $runId = (Get-Content -LiteralPath (Join-Path $plan 'order.json') -Raw | ConvertFrom-Json).run_id
    $results = foreach ($laneName in @('primary', 'secondary')) {
        $solo = Join-Path $directory "solo-$laneName"
        if (-not (Test-PacedSeal $solo)) { (Invoke-PacedCheck $laneName $solo).WaitForExit() }
        Read-PacedOutcome $solo $laneName 'solo'
    }
    $overlap = Get-ChildItem -LiteralPath $directory -Directory -Filter 'overlap-*' | Sort-Object Name -Descending |
        Where-Object { (Test-PacedSeal (Join-Path $_.FullName 'primary')) -and
            (Test-PacedSeal (Join-Path $_.FullName 'secondary')) } | Select-Object -First 1
    if ($overlap) {
        $overlapRoot = $overlap.FullName
    } else {
        $overlapRoot = Join-Path $directory "overlap-$(Get-Date -Format yyyyMMdd-HHmmss-fff)"
        $first = Invoke-PacedCheck 'primary' (Join-Path $overlapRoot 'primary')
        $second = Invoke-PacedCheck 'secondary' (Join-Path $overlapRoot 'secondary')
        $first.WaitForExit()
        $second.WaitForExit()
    }
    $primary = Read-PacedOutcome (Join-Path $overlapRoot 'primary') 'primary' 'overlap'
    $other = Read-PacedOutcome (Join-Path $overlapRoot 'secondary') 'secondary' 'overlap'
    $latestStart = @($primary.started_at, $other.started_at) | Sort-Object -Descending | Select-Object -First 1
    $earliestEnd = @($primary.finished_at, $other.finished_at) | Sort-Object | Select-Object -First 1
    $report = [ordered]@{
        seed = 639001
        overlap_seconds = [Math]::Max(0, ($earliestEnd - $latestStart).TotalSeconds)
        purpose = 'Engineering measurements of a shared-host testbed. Review before any held-out parallel run.'
        runs = @($results) + @($primary, $other)
    }
    $reportPath = Join-Path $directory 'comparison.json'
    [IO.File]::WriteAllText($reportPath, ($report | ConvertTo-Json -Depth 9))
    Write-Output $reportPath
} finally {
    $lock.Dispose()
}
