[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'
$repo = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
Set-Location -LiteralPath $repo
$campaign = Join-Path $repo 'artifacts/raw/gemma-study-20261211'
$progress = Join-Path $campaign 'progress'
$launcher = Join-Path $PSScriptRoot 'run-gemma-study.ps1'
$prepare = Join-Path $PSScriptRoot 'prepare-gemma-study.py'
$python = Join-Path $repo '.venv/Scripts/python.exe'
$shell = (Get-Process -Id $PID).Path
New-Item -ItemType Directory -Force $progress | Out-Null

function Set-QueueState([string]$State, [string]$Stage, [string]$Message) {
    $record = [ordered]@{
        state = $State
        stage = $Stage
        message = $Message
        updated_at = Get-Date -Format o
        coordinator_pid = $PID
    }
    $target = Join-Path $progress 'queue-state.json'
    $temporary = "$target.$PID.tmp"
    [IO.File]::WriteAllText($temporary, ($record | ConvertTo-Json))
    [IO.File]::Move($temporary, $target, $true)
    Write-Output "$($record.updated_at) $State $Stage $Message"
}

function Wait-LiveDispatchers {
    do {
        $live = @(Get-CimInstance Win32_Process -Filter "Name = 'pwsh.exe' OR Name = 'powershell.exe' OR Name = 'python.exe'" |
            Where-Object {
                $_.CommandLine -and (
                    ($_.CommandLine.Contains($launcher, [StringComparison]::OrdinalIgnoreCase) -and
                        $_.CommandLine -match '\s-Stage\s+') -or
                    ($_.CommandLine.Contains($campaign, [StringComparison]::OrdinalIgnoreCase) -and
                        $_.CommandLine -match 'ecostream\.cli run-plan')
                )
            })
        if ($live.Count) { Start-Sleep -Seconds 5 }
    } while ($live.Count)
}

function Complete-Stage([string]$Stage, [string[]]$Reports) {
    Set-QueueState 'waiting' $Stage 'Following any live dispatcher before using the shared testbed.'
    Wait-LiveDispatchers
    for ($attempt = 1; $attempt -le 3; $attempt++) {
        $missing = @($Reports | Where-Object { -not (Test-Path -LiteralPath (Join-Path $campaign $_)) })
        if (-not $missing.Count) { return }
        Set-QueueState 'running' $Stage "Launching or resuming from sealed episodes. Attempt $attempt of 3."
        $log = Join-Path $progress ("queue-$Stage-$(Get-Date -Format yyyyMMdd-HHmmss-fff)")
        $child = Start-Process -FilePath $shell -ArgumentList @(
            '-NoProfile', '-File', ('"{0}"' -f $launcher), '-Stage', $Stage
        ) -WorkingDirectory $repo -WindowStyle Hidden -RedirectStandardOutput "$log.stdout.log" `
            -RedirectStandardError "$log.stderr.log" -PassThru
        $child.WaitForExit()
        Wait-LiveDispatchers
        $missing = @($Reports | Where-Object { -not (Test-Path -LiteralPath (Join-Path $campaign $_)) })
        if (-not $missing.Count) { return }
        if ($attempt -lt 3) { Start-Sleep -Seconds (15 * $attempt) }
    }
    throw "$Stage did not produce its verified reports after three launches. Last log: $log.stderr.log"
}

$lockPath = Join-Path $progress '.queue.lock'
try {
    $lock = [IO.File]::Open($lockPath, [IO.FileMode]::OpenOrCreate, [IO.FileAccess]::ReadWrite, [IO.FileShare]::None)
} catch [IO.IOException] {
    if (($_.Exception.HResult -band 0xffff) -notin @(32, 33)) { throw }
    Write-Output 'The queue is already running.'
    exit 0
}

try {
    $stage = 'DeadlineDiagnostic'
    Complete-Stage $stage @('deadline-diagnostic/supervisor-deadline-diagnostic.md')
    $stage = 'ActionProfiles'
    Complete-Stage $stage @('main-action-development/observed-checks.json', 'main-action-development/replay-audit/index.json')

    $smokePath = Join-Path $campaign 'secondary-testbed/smoke-result.json'
    if ((Test-Path -LiteralPath $smokePath) -and
        (Get-Content -LiteralPath $smokePath -Raw | ConvertFrom-Json).result -eq 'check_pass') {
        try {
            Complete-Stage 'ParallelComparison' @('secondary-testbed/paced-comparison/comparison.json')
        } catch {
            Set-QueueState 'parallel_check_failed' 'ParallelComparison' $_.Exception.Message
        }
    }

    $stage = 'ActionReadinessRepeat'
    Complete-Stage $stage @('action-readiness-repeat/observed-checks.json')
    $stage = 'TerminalTelemetry'
    Complete-Stage $stage @('terminal-telemetry-check/observed-checks.json')
    $stage = 'NativeTransportCheck'
    Complete-Stage $stage @('native-transport-check/observed-checks.json')
    $stage = 'CheckpointCalibration'
    Complete-Stage $stage @('checkpoint-action-calibration/observed-checks.json')
    $stage = 'WorkerNativeReadiness'
    Complete-Stage $stage @('worker-native-readiness/observed-checks.json')
    $stage = 'WorkerCalibration'
    Complete-Stage $stage @('worker-action-calibration/observed-checks.json')
    $stage = 'NativeCoverageReadiness'
    Complete-Stage $stage @('native-coverage-readiness/observed-checks.json')
    $stage = 'TrafficCalibration'
    Complete-Stage $stage @('traffic-action-calibration/observed-checks.json')
    $stage = 'LoadSkewReadiness'
    Complete-Stage $stage @('load-skew-readiness/observed-checks.json')
    $stage = 'LoadSkewCalibration'
    Complete-Stage $stage @('load-skew-action-calibration/observed-checks.json')

    $stage = 'Main'
    $protocol = Join-Path $campaign 'main-protocol.yaml'
    $settings = Join-Path $campaign 'main-settings.yaml'
    $order = Join-Path $campaign 'main/order.json'
    Set-QueueState 'awaiting_calibration' $stage 'Waiting for the calibrated model and verified frozen main plan.'
    while (-not ((Test-Path -LiteralPath $order) -and (Test-Path -LiteralPath $protocol) -and
            (Test-Path -LiteralPath $settings))) {
        Start-Sleep -Seconds 30
    }
    & $python $prepare freeze-main --protocol $protocol --settings $settings
    if ($LASTEXITCODE -ne 0) { throw 'The frozen plan failed main-study validation.' }
    Complete-Stage $stage @('main/supervisor-part-1.md', 'main/supervisor-part-2.md')
    Set-QueueState 'completed' $stage 'Both main-study reports were generated.'
} catch {
    Set-QueueState 'failed' $stage $_.Exception.Message
    throw
} finally {
    $lock.Dispose()
}
