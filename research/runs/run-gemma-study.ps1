[CmdletBinding()]
param([ValidateSet('Pilot', 'Readiness', 'Nominal', 'Adaptive', 'Idempotent', 'Stress', 'Tune', 'Sweep', 'Bracket', 'RepeatPressure', 'DeadlineDiagnostic', 'ActionProfiles', 'ParallelComparison', 'ActionReadinessRepeat', 'TerminalTelemetry', 'NativeTransportCheck', 'CheckpointCalibration', 'WorkerNativeReadiness', 'WorkerCalibration', 'NativeCoverageReadiness', 'TrafficCalibration', 'LoadSkewReadiness', 'LoadSkewCalibration', 'RescaleCheckpointReplay', 'WorkerCheckpointCalibration', 'LoadSkewCheckpointReplay', 'LoadSkewCheckpointCalibration', 'SinkCapacityReadiness', 'SinkCapacityLaneB', 'DeadlineRescaleLaneA', 'DeadlineRescaleLaneB', 'MainQualificationA', 'MainQualificationB', 'MainSinkFollowupA', 'MainSinkFollowupB', 'MainReleaseCalibrationA', 'MainReleaseCalibrationB', 'MainPart1', 'MainPart2', 'Main')][string]$Stage = 'Pilot')

$ErrorActionPreference = 'Stop'
Set-Location (Join-Path $PSScriptRoot '../..')
$campaign = Join-Path $PWD 'artifacts/raw/gemma-study-20261211'
$python = Join-Path $PWD '.venv/Scripts/python.exe'
$engine = Join-Path $PWD '.tools/gemma4'
$modelID = 'gemma-4-12b-it-qat-q4_0-93567e57'
$actionStages = @{
    ActionReadinessRepeat = @{ Name = 'action-readiness-repeat'; Count = 4 }
    TerminalTelemetry = @{ Name = 'terminal-telemetry-check'; Count = 3 }
    NativeTransportCheck = @{ Name = 'native-transport-check'; Count = 2; Native = $true }
    CheckpointCalibration = @{ Name = 'checkpoint-action-calibration'; Count = 8; Native = $true; Calibration = $true }
    WorkerNativeReadiness = @{ Name = 'worker-native-readiness'; Count = 4; Native = $true }
    WorkerCalibration = @{ Name = 'worker-action-calibration'; Count = 8; Native = $true; Calibration = $true }
    NativeCoverageReadiness = @{ Name = 'native-coverage-readiness'; Count = 12; Native = $true }
    TrafficCalibration = @{ Name = 'traffic-action-calibration'; Count = 16; Native = $true; Calibration = $true }
    LoadSkewReadiness = @{ Name = 'load-skew-readiness'; Count = 4; Native = $true }
    LoadSkewCalibration = @{ Name = 'load-skew-action-calibration'; Count = 8; Native = $true; Calibration = $true }
    RescaleCheckpointReplay = @{
        Name = 'rescale-checkpoint-replay'
        Count = 1
        Native = $true
        Settings = 'config/experiments/gemma-rescale-checkpoint-replay-settings.yaml'
    }
    WorkerCheckpointCalibration = @{
        Name = 'worker-checkpoint-calibration'
        Count = 8
        Native = $true
        Settings = 'config/experiments/gemma-worker-checkpoint-calibration-settings.yaml'
    }
    LoadSkewCheckpointReplay = @{
        Name = 'load-skew-checkpoint-replay'
        Count = 2
        Native = $true
        Settings = 'config/experiments/gemma-rescale-checkpoint-replay-settings.yaml'
    }
    LoadSkewCheckpointCalibration = @{
        Name = 'load-skew-checkpoint-calibration'
        Count = 8
        Native = $true
        Settings = 'config/experiments/gemma-worker-checkpoint-calibration-settings.yaml'
    }
    SinkCapacityReadiness = @{
        Name = 'sink-capacity-readiness'
        Count = 2
        Native = $true
        Settings = 'config/experiments/gemma-sink-capacity-readiness-settings.yaml'
    }
    SinkCapacityLaneB = @{
        Name = 'sink-capacity-lane-b'
        Count = 2
        Native = $true
        Settings = 'config/experiments/gemma-sink-capacity-lane-b-settings.yaml'
        Context = 'k3d-ecostream-lane-b'
        Prometheus = 'http://127.0.0.1:19092'
    }
    DeadlineRescaleLaneA = @{
        Name = 'deadline-rescale-lane-a'
        Count = 12
        Native = $true
        FixedPlan = $true
    }
    DeadlineRescaleLaneB = @{
        Name = 'deadline-rescale-lane-b'
        Count = 12
        Native = $true
        FixedPlan = $true
        Context = 'k3d-ecostream-lane-b'
        Prometheus = 'http://127.0.0.1:19092'
    }
    MainQualificationA = @{
        Name = 'main-parallel-qualification-a'
        Count = 1
        Native = $true
        FixedPlan = $true
        Qualification = $true
    }
    MainQualificationB = @{
        Name = 'main-parallel-qualification-b'
        Count = 1
        Native = $true
        FixedPlan = $true
        Qualification = $true
        Context = 'k3d-ecostream-lane-b'
        Prometheus = 'http://127.0.0.1:19092'
    }
    MainSinkFollowupA = @{
        Name = 'main-sink-followup-a'
        Count = 2
        Native = $true
        FixedPlan = $true
        SinkFollowup = $true
    }
    MainSinkFollowupB = @{
        Name = 'main-sink-followup-b'
        Count = 2
        Native = $true
        FixedPlan = $true
        SinkFollowup = $true
        Context = 'k3d-ecostream-lane-b'
        Prometheus = 'http://127.0.0.1:19092'
    }
    MainReleaseCalibrationA = @{
        Name = 'main-release-calibration-a'
        Count = 26
        Native = $true
        FixedPlan = $true
        ReleaseCalibration = $true
    }
    MainReleaseCalibrationB = @{
        Name = 'main-release-calibration-b'
        Count = 26
        Native = $true
        FixedPlan = $true
        ReleaseCalibration = $true
        Context = 'k3d-ecostream-lane-b'
        Prometheus = 'http://127.0.0.1:19092'
    }
}
New-Item -ItemType Directory -Force $campaign | Out-Null

function Write-Milestone([string]$Message) {
    $entry = "$(Get-Date -Format o) $Message"
    Add-Content -LiteralPath (Join-Path $campaign 'lifecycle.log') -Value $entry
    Write-Output $entry
}

function Test-StudyKafka {
    & wsl.exe -d EcoStreamUbuntu -- timeout 12s kubectl --context k3d-ecostream -n ecostream exec kafka-0 -- `
        /opt/kafka/bin/kafka-broker-api-versions.sh --bootstrap-server kafka.ecostream.svc:9092 2>$null | Out-Null
    return $LASTEXITCODE -eq 0
}

function Wait-StudyKafka {
    for ($attempt = 1; $attempt -le 3; $attempt++) {
        if (Test-StudyKafka) { return }
        Start-Sleep -Seconds 3
    }
    $lease = & wsl.exe -d EcoStreamUbuntu -- kubectl --context k3d-ecostream -n ecostream `
        get lease ecostream-active-episode --ignore-not-found -o name
    if ($LASTEXITCODE -ne 0 -or $lease) { throw 'Kafka preflight failed while episode ownership was unresolved.' }

    Write-Milestone 'Restarting the unresponsive study Kafka broker before dispatch.'
    & wsl.exe -d EcoStreamUbuntu -- kubectl --context k3d-ecostream -n ecostream rollout restart statefulset/kafka
    if ($LASTEXITCODE -ne 0) { throw 'Could not restart the study Kafka broker.' }
    & wsl.exe -d EcoStreamUbuntu -- kubectl --context k3d-ecostream -n ecostream rollout status statefulset/kafka --timeout=90s
    if ($LASTEXITCODE -ne 0) { throw 'The study Kafka broker did not restart successfully.' }
    for ($attempt = 1; $attempt -le 3; $attempt++) {
        if (Test-StudyKafka) { return }
        Start-Sleep -Seconds 3
    }
    throw 'The study Kafka broker still cannot answer requests after restarting.'
}

function Open-StudyServices {
    & ./infrastructure/start-local-runtime.ps1
    Wait-StudyKafka
    if (-not (Get-NetTCPConnection -State Listen -LocalPort 9090 -ErrorAction SilentlyContinue)) {
        Start-Process -FilePath 'wsl.exe' -ArgumentList @(
            '-d','EcoStreamUbuntu','--','kubectl','-n','ecostream','port-forward','svc/prometheus','9090:9090'
        ) -WindowStyle Hidden -RedirectStandardOutput "$engine/prometheus.stdout.log" `
            -RedirectStandardError "$engine/prometheus.stderr.log" | Out-Null
    }
    if (-not (Get-NetTCPConnection -State Listen -LocalPort 18082 -ErrorAction SilentlyContinue)) {
        $weights = Join-Path $engine 'gemma-4-12b-it-qat-q4_0.gguf'
        if ((Get-FileHash -LiteralPath $weights).Hash.ToLower() -ne `
            '93567e57a8fe10b23569b9d9ec38cd005deedf71e29477c421a4b83f418a538b') {
            throw 'Gemma model checksum mismatch'
        }
        Start-Process -FilePath (Join-Path $engine 'llama-cuda/llama-server.exe') -ArgumentList @(
            '--model',('"{0}"' -f $weights),'--alias',$modelID,'--host','127.0.0.1','--port','18082',
            '--gpu-layers','99','--ctx-size','8192','--parallel','1','--reasoning','off','--no-ui'
        ) -WorkingDirectory $engine -WindowStyle Hidden -RedirectStandardOutput "$engine/server.stdout.log" `
            -RedirectStandardError "$engine/server.stderr.log" | Out-Null
    }
    for ($attempt = 0; $attempt -lt 30; $attempt++) {
        try {
            $models = Invoke-RestMethod 'http://127.0.0.1:18082/v1/models' -TimeoutSec 2
            $metrics = Invoke-RestMethod 'http://127.0.0.1:9090/-/ready' -TimeoutSec 2
            if ($models.data.id -contains $modelID -and $metrics) { return }
        } catch {
            Start-Sleep -Seconds 2
        }
    }
    throw 'The pinned Gemma and Prometheus endpoints did not both pass readiness.'
}

function Open-SecondaryStudyServices {
    $context = 'k3d-ecostream-lane-b'
    $monitoring = Join-Path $campaign 'secondary-testbed'
    & wsl.exe -d EcoStreamUbuntu -- timeout 12s kubectl --context $context -n ecostream exec kafka-0 -- `
        /opt/kafka/bin/kafka-broker-api-versions.sh --bootstrap-server kafka.ecostream.svc:9092 2>$null | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'The second testbed Kafka broker did not pass readiness.' }
    try {
        Invoke-RestMethod 'http://127.0.0.1:19092/-/ready' -TimeoutSec 2 | Out-Null
        return
    } catch {
        $tag = Get-Date -Format yyyyMMdd-HHmmss
        $forward = Start-Process -FilePath 'wsl.exe' -ArgumentList @(
            '-d','EcoStreamUbuntu','--','kubectl','--context',$context,'-n','ecostream','port-forward',
            '--address','127.0.0.1','svc/prometheus','19092:9090'
        ) -WindowStyle Hidden -RedirectStandardOutput "$monitoring/prometheus-$tag.stdout.log" `
            -RedirectStandardError "$monitoring/prometheus-$tag.stderr.log" -PassThru
        Set-Content -LiteralPath (Join-Path $monitoring 'prometheus.pid') -Value $forward.Id
    }
    for ($attempt = 1; $attempt -le 15; $attempt++) {
        try {
            Invoke-RestMethod 'http://127.0.0.1:19092/-/ready' -TimeoutSec 2 | Out-Null
            return
        } catch {
            if ($forward.HasExited) { break }
            Start-Sleep -Seconds 2
        }
    }
    throw 'The second testbed Prometheus endpoint did not pass readiness.'
}

function Wait-MainInterpreter {
    for ($attempt = 1; $attempt -le 45; $attempt++) {
        try {
            $models = Invoke-RestMethod 'http://127.0.0.1:18082/v1/models' -TimeoutSec 2
            if ($models.data.id -contains $modelID) { return }
        } catch {
            # The primary dispatcher can still be starting the shared interpreter.
        }
        Start-Sleep -Seconds 2
    }
    throw 'The pinned Gemma interpreter was unavailable to the second main dispatcher.'
}

function Invoke-StudyBatch([string]$Name, [string]$Option, [int]$Value, [string]$Image = 'ecostream/workloads:study-r2',
    [switch]$NativeKubectl, [string]$Context = 'k3d-ecostream', [string]$Prometheus = 'http://127.0.0.1:9090',
    [string]$RunFolder = 'runs') {
    $plan = Join-Path $campaign $Name
    $runs = Join-Path $plan $RunFolder
    $entries = Get-Content -Raw -LiteralPath (Join-Path $plan 'order.json') | ConvertFrom-Json
    if ($Option -eq '--part') { $entries = @($entries | Where-Object part -eq $Value) }
    Write-Milestone "Dispatching $Name $Option $Value."
    $previousSeals = -1
    $transport = @()
    if ($NativeKubectl) { $transport = @('--wsl-distro', '') }
    for (;;) {
        & $python -m ecostream.cli run-plan $plan $Option $Value --resume --image $Image --output $runs `
            --context $Context --prometheus $Prometheus @transport
        $sealed = @($entries | Where-Object {
            Test-Path -LiteralPath (Join-Path $runs "$($_.run_id)/sha256.json")
        }).Count
        if ($sealed -eq $entries.Count) { break }
        if ($sealed -le $previousSeals) { throw "$Name made no progress after retry. $sealed assignments are sealed." }
        $previousSeals = $sealed
        Write-Milestone "Recovering $Name from $sealed sealed assignments."
    }
    Write-Milestone "All $($entries.Count) requested $Name assignments sealed."
}

function Invoke-NativeTransportCheck([string]$Name, [int]$Count, [string]$Context = 'k3d-ecostream',
    [string]$Prometheus = 'http://127.0.0.1:9090', [string]$Option = '--count', [string]$RunFolder = 'runs') {
    $native = (Resolve-Path -LiteralPath '.tools/kubectl-v1.31.5/kubectl.exe').Path
    $rawConfig = & wsl.exe -d EcoStreamUbuntu -- kubectl --context $Context config view --minify --flatten --raw -o json
    if ($LASTEXITCODE -ne 0) { throw "Could not read the $Context cluster configuration." }
    $config = ($rawConfig -join "`n") | ConvertFrom-Json -AsHashtable
    if ($config.clusters.Count -ne 1 -or $config.contexts.Count -ne 1 -or
        $config.contexts[0].name -ne $Context) { throw 'Unexpected Kubernetes context for the native check.' }
    $endpoint = [UriBuilder]$config.clusters[0].cluster.server
    if ($endpoint.Scheme -ne 'https' -or $endpoint.Host -notin @('0.0.0.0', '127.0.0.1', 'localhost')) {
        throw 'The native check requires the local Kubernetes API.'
    }
    $endpoint.Host = '127.0.0.1'
    $config.clusters[0].cluster.server = $endpoint.Uri.AbsoluteUri
    $privateFolder = Join-Path ([Environment]::GetFolderPath('LocalApplicationData')) 'EcoStreamAgent'
    New-Item -ItemType Directory -Force $privateFolder | Out-Null
    $temporaryConfig = Join-Path $privateFolder "native-kubectl-$([guid]::NewGuid().ToString('N')).json"
    $previousConfig = $env:KUBECONFIG
    $previousPath = $env:PATH
    try {
        [IO.File]::WriteAllText($temporaryConfig, ($config | ConvertTo-Json -Depth 25))
        $env:KUBECONFIG = $temporaryConfig
        $env:PATH = "$(Split-Path -Parent $native);$previousPath"
        & $native --context $Context --request-timeout=5s get --raw=/readyz | Out-Null
        if ($LASTEXITCODE -ne 0) { throw 'Native kubectl could not reach the local Kubernetes API.' }
        Invoke-StudyBatch $Name $Option $Count 'ecostream/workloads:study-r3-idempotent' -NativeKubectl `
            -Context $Context -Prometheus $Prometheus -RunFolder $RunFolder
    } finally {
        $env:KUBECONFIG = $previousConfig
        $env:PATH = $previousPath
        if (Test-Path -LiteralPath $temporaryConfig) { Remove-Item -LiteralPath $temporaryConfig }
    }
}

function Wait-StudyLauncher([string]$Name, [string]$StageName) {
    $pidPath = Join-Path $campaign "$Name.pid"
    if (Test-Path -LiteralPath $pidPath) {
        $launcherPid = [int](Get-Content -LiteralPath $pidPath)
        $launcher = Get-CimInstance Win32_Process -Filter "ProcessId = $launcherPid"
        if ($launcher.CommandLine -match "run-gemma-study.ps1.*-Stage $StageName") {
            while (Get-Process -Id $launcherPid -ErrorAction SilentlyContinue) { Start-Sleep -Seconds 5 }
        }
    }
}

function Confirm-CheckpointStage([string]$Name, [int]$Count, [int]$Rescales) {
    $plan = Join-Path $campaign $Name
    $checks = @(Get-Content -LiteralPath (Join-Path $plan 'observed-checks.json') -Raw | ConvertFrom-Json)
    if ($checks.Count -ne $Count -or @($checks | Where-Object assigned -eq 'parallelism-4').Count -ne $Rescales) {
        throw "$Name requires $Count verified assignments with $Rescales rescale attempts."
    }
    foreach ($check in $checks) {
        $summary = Get-Content -LiteralPath (Join-Path $plan "runs/$($check.run)/summary.json") -Raw |
            ConvertFrom-Json
        if (-not ($summary.slo_pass -and $summary.cleared -and $summary.resource_complete -and
                $check.oracle -eq 'pass')) {
            throw "$Name failed the service checks for $($check.run)."
        }
        if ($check.assigned -eq 'parallelism-4') {
            $outcome = @(Get-Content -LiteralPath (Join-Path $plan "runs/$($check.run)/actions.json") -Raw |
                ConvertFrom-Json)
            if ($outcome.Count -ne 1 -or -not $outcome[0].retained -or
                    -not $outcome[0].applied_settings.pre_rescale_checkpoint) {
                throw "The rescale was not retained using a fresh checkpoint for $($check.run)."
            }
        }
    }
}

function Save-ReplayAudit([string]$Plan) {
    $report = Join-Path $Plan 'replay-audit'
    New-Item -ItemType Directory -Force $report | Out-Null
    $volume = (& wsl.exe -d EcoStreamUbuntu -- kubectl -n ecostream get pvc flink-state -o 'jsonpath={.spec.volumeName}').Trim()
    $storagePath = (& wsl.exe -d EcoStreamUbuntu -- kubectl get pv $volume -o 'jsonpath={.spec.local.path}').Trim()
    if ($storagePath -notmatch '^/var/lib/rancher/k3s/storage/pvc-[a-f0-9-]+_ecostream_flink-state$') {
        throw 'Unexpected path for the study state volume.'
    }
    $entries = Get-Content -LiteralPath (Join-Path $Plan 'order.json') -Raw | ConvertFrom-Json
    $index = foreach ($entry in $entries) {
        $runtime = Get-Content -LiteralPath (Join-Path $Plan "runs/$($entry.run_id)/private/runtime.json") -Raw | ConvertFrom-Json
        $resource = $runtime.resource_name
        $expected = '^' + [regex]::Escape($entry.run_id) + '-[a-f0-9]{8}$'
        if ($resource -notmatch $expected) { throw "Unexpected resource name for $($entry.run_id)." }
        $lines = @(& wsl.exe -d EcoStreamUbuntu -- docker exec k3d-ecostream-server-0 find `
            "$storagePath/episodes/$resource" -maxdepth 1 -type f -name 'replayed-*.csv' -exec cat '{}' '+')
        $captured = $LASTEXITCODE -eq 0
        $output = Join-Path $report "$($entry.run_id).csv"
        [System.IO.File]::WriteAllLines($output, [string[]]$lines)
        [ordered]@{
            run_id = $entry.run_id
            captured = $captured
            suppressed_attempts = $(if ($captured) { $lines.Count } else { $null })
            sha256 = (Get-FileHash -LiteralPath $output -Algorithm SHA256).Hash.ToLower()
        }
    }
    $index | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $report 'index.json') -Encoding utf8
}

try {
    if ($Stage -in @('DeadlineRescaleLaneA', 'DeadlineRescaleLaneB') -and
            (Test-Path -LiteralPath (Join-Path $campaign 'deadline-rescale/canceled.json'))) {
        throw 'The user canceled the deadline comparison.'
    }
    Start-Process -FilePath $python -ArgumentList @('research/runs/track-gemma-study.py', '--watch') `
        -WorkingDirectory $PWD -WindowStyle Hidden | Out-Null
    if ($Stage -eq 'Readiness') {
        $pilotReport = Join-Path $campaign 'pilot/supervisor-pilot.md'
        while (-not (Test-Path -LiteralPath $pilotReport)) {
            $pilotPIDPath = Join-Path $campaign 'dispatcher.pid'
            if ((Test-Path -LiteralPath $pilotPIDPath) -and
                -not (Get-Process -Id ([int](Get-Content $pilotPIDPath)) -ErrorAction SilentlyContinue)) {
                throw 'The pilot dispatcher exited before delivering its report. Resume the Pilot stage first.'
            }
            Start-Sleep -Seconds 15
        }
    }
    if ($Stage -in @('Idempotent', 'Stress', 'Tune', 'Sweep')) { Wait-StudyLauncher adaptive Adaptive }
    if ($Stage -in @('Stress', 'Tune', 'Sweep')) { Wait-StudyLauncher idempotent Idempotent }
    if ($Stage -in @('Tune', 'Sweep')) { Wait-StudyLauncher stress Stress }
    if ($Stage -eq 'Sweep') { Wait-StudyLauncher tune Tune }
    if ($Stage -eq 'Bracket') { Wait-StudyLauncher sweep Sweep }
    if ($Stage -eq 'RepeatPressure') { Wait-StudyLauncher bracket Bracket }
    if ($Stage -eq 'DeadlineDiagnostic') { Wait-StudyLauncher repeat-pressure RepeatPressure }
    if ($Stage -eq 'ActionProfiles') { Wait-StudyLauncher deadline-diagnostic DeadlineDiagnostic }
    if ($Stage -eq 'NativeTransportCheck') { Wait-StudyLauncher terminal-telemetry-check TerminalTelemetry }
    if ($Stage -eq 'CheckpointCalibration') { Wait-StudyLauncher native-transport-check NativeTransportCheck }
    if ($Stage -eq 'WorkerNativeReadiness') { Wait-StudyLauncher checkpoint-action-calibration CheckpointCalibration }
    if ($Stage -eq 'WorkerCalibration') { Wait-StudyLauncher worker-native-readiness WorkerNativeReadiness }
    if ($Stage -eq 'NativeCoverageReadiness') { Wait-StudyLauncher worker-action-calibration WorkerCalibration }
    if ($Stage -eq 'LoadSkewReadiness') { Wait-StudyLauncher traffic-action-calibration TrafficCalibration }
    if ($Stage -eq 'LoadSkewCalibration') {
        Wait-StudyLauncher load-skew-readiness LoadSkewReadiness
        if (-not (Test-Path -LiteralPath (Join-Path $campaign 'load-skew-readiness/observed-checks.json'))) {
            throw 'The load-skew readiness report is required before calibration.'
        }
    }
    if ($Stage -eq 'LoadSkewCheckpointReplay') {
        Wait-StudyLauncher worker-checkpoint-calibration WorkerCheckpointCalibration
        Confirm-CheckpointStage worker-checkpoint-calibration 8 4
    }
    if ($Stage -eq 'LoadSkewCheckpointCalibration') {
        Wait-StudyLauncher load-skew-checkpoint-replay LoadSkewCheckpointReplay
        Confirm-CheckpointStage load-skew-checkpoint-replay 2 2
    }
    if ($Stage -in @('SinkCapacityReadiness', 'SinkCapacityLaneB')) {
        Wait-StudyLauncher load-skew-checkpoint-calibration LoadSkewCheckpointCalibration
    }
    if ($Stage -eq 'TrafficCalibration') {
        Wait-StudyLauncher native-coverage-readiness NativeCoverageReadiness
        if (-not (Test-Path -LiteralPath (Join-Path $campaign 'native-coverage-readiness/observed-checks.json'))) {
            throw 'The native-client coverage readiness report is required before traffic calibration.'
        }
    }
    if ($Stage -eq 'DeadlineRescaleLaneA') {
        Wait-StudyLauncher sink-capacity-readiness SinkCapacityReadiness
    }
    if ($Stage -eq 'DeadlineRescaleLaneB') {
        Wait-StudyLauncher sink-capacity-lane-b SinkCapacityLaneB
    }
    if ($Stage -in @('MainQualificationA', 'MainQualificationB')) {
        Wait-StudyLauncher main-sink-followup-a MainSinkFollowupA
        Wait-StudyLauncher main-sink-followup-b MainSinkFollowupB
        if ($Stage -eq 'MainQualificationB') {
            Wait-StudyLauncher main-parallel-qualification-a MainQualificationA
        }
    }
    if ($Stage -in @('MainReleaseCalibrationA', 'MainReleaseCalibrationB')) {
        Wait-StudyLauncher main-parallel-qualification-a MainQualificationA
        Wait-StudyLauncher main-parallel-qualification-b MainQualificationB
    }
    if ($Stage -in @('SinkCapacityLaneB', 'DeadlineRescaleLaneB', 'MainQualificationB', 'MainSinkFollowupB',
            'MainReleaseCalibrationB', 'MainPart2')) {
        Open-SecondaryStudyServices
    } elseif ($Stage -ne 'Main') {
        Open-StudyServices
    }
    if ($Stage -eq 'Pilot') {
        & $python research/runs/prepare-gemma-study.py plan
        if ($LASTEXITCODE -ne 0) { throw 'Fresh schedule creation failed.' }
        Invoke-StudyBatch development --count 6
        Invoke-StudyBatch calibration --count 6
        if (-not (Test-Path -LiteralPath (Join-Path $campaign 'pilot-model.json'))) {
            & $python research/runs/prepare-gemma-study.py fit
            if ($LASTEXITCODE -ne 0) { throw 'The fresh Gemma pilot fit failed.' }
        }
        & $python -m ecostream.cli pilot-readiness config/experiments/pilot-24.yaml config/experiments/pilot-gemma-settings.yaml
        if ($LASTEXITCODE -ne 0) { throw 'The fitted Gemma pilot failed readiness.' }
        Invoke-StudyBatch pilot --count 24
        & $python research/runs/prepare-gemma-study.py report
        if ($LASTEXITCODE -ne 0) { throw 'Could not verify and report the pilot.' }
        Write-Milestone 'Pilot results are ready. The full protocol still requires intervention validation and a frozen plan.'
    } elseif ($Stage -eq 'Readiness') {
        & $python research/runs/prepare-gemma-study.py plan
        if ($LASTEXITCODE -ne 0) { throw 'Could not prepare the intervention readiness assignments.' }
        Invoke-StudyBatch intervention-check --count 8
        & $python -m ecostream.cli observed-checks (Join-Path $campaign 'intervention-check/runs') `
            --output (Join-Path $campaign 'intervention-check/observed-checks.json')
        if ($LASTEXITCODE -ne 0) { throw 'Could not verify and report the intervention checks.' }
        Write-Milestone 'Intervention checks are ready for review against the service target.'
    } elseif ($Stage -eq 'Nominal') {
        $plan = Join-Path $campaign 'nominal-coverage'
        if (-not (Test-Path -LiteralPath (Join-Path $plan 'order.json'))) {
            & $python -m ecostream.cli plan config/experiments/gemma-nominal-coverage.yaml `
                (Join-Path $campaign 'development-settings.yaml') $plan
            if ($LASTEXITCODE -ne 0) { throw 'Could not prepare the nominal coverage assignments.' }
        }
        Invoke-StudyBatch nominal-coverage --count 12
        $report = Join-Path $plan 'observed-checks.json'
        if (-not (Test-Path -LiteralPath $report)) {
            & $python -m ecostream.cli observed-checks (Join-Path $plan 'runs') --output $report
            if ($LASTEXITCODE -ne 0) { throw 'Could not verify and report nominal coverage.' }
        }
        Write-Milestone 'Nominal checks are ready for review across all workloads and state-size candidates.'
    } elseif ($Stage -eq 'Adaptive') {
        $plan = Join-Path $campaign 'adaptive-rescale'
        if (-not (Test-Path -LiteralPath (Join-Path $plan 'order.json'))) {
            & $python -m ecostream.cli plan config/experiments/gemma-adaptive-rescale-check.yaml `
                config/experiments/gemma-adaptive-rescale-settings.yaml $plan
            if ($LASTEXITCODE -ne 0) { throw 'Could not prepare the adaptive rescale checks.' }
        }
        Invoke-StudyBatch adaptive-rescale --count 4
        $report = Join-Path $plan 'observed-checks.json'
        if (-not (Test-Path -LiteralPath $report)) {
            & $python -m ecostream.cli observed-checks (Join-Path $plan 'runs') --output $report
            if ($LASTEXITCODE -ne 0) { throw 'Could not verify and report the adaptive rescale checks.' }
        }
        Write-Milestone 'Adaptive rescale checks are ready for review against the service target.'
    } elseif ($Stage -eq 'Idempotent') {
        $plan = Join-Path $campaign 'idempotent-rescale'
        $image = 'ecostream/workloads:study-r3-idempotent'
        $overlay = Join-Path $campaign 'idempotent-build/overlay'
        if (-not (Test-Path -LiteralPath (Join-Path $plan 'order.json'))) {
            $builtID = & wsl.exe -d EcoStreamUbuntu -- docker image inspect $image --format '{{.Id}}'
            if ($LASTEXITCODE -ne 0 -or $builtID.Trim() -ne
                'sha256:63da8508c84a377793ca3dc8d7002328bbfbb9a9978879260b44d6995b5b9afb') {
                throw 'The tested idempotent workload image is unavailable.'
            }
            $application = 'workloads/src/main/java/org/ecostream/workloads/EpisodeAuditSink.java'
            & git diff --quiet -- $application
            if ($LASTEXITCODE -ne 0 -and (Get-FileHash $application).Hash -ne
                (Get-FileHash (Join-Path $overlay 'EpisodeAuditSink.java')).Hash) {
                throw 'The audit sink source has other changes.'
            }
            Copy-Item -LiteralPath (Join-Path $overlay 'EpisodeAuditSink.java') -Destination $application -Force
            Copy-Item -LiteralPath (Join-Path $overlay 'EpisodeAuditSinkTest.java') `
                -Destination 'workloads/src/test/java/org/ecostream/workloads/EpisodeAuditSinkTest.java' -Force
            & $python -m ecostream.cli plan config/experiments/gemma-adaptive-rescale-check.yaml `
                config/experiments/gemma-adaptive-rescale-settings.yaml $plan
            if ($LASTEXITCODE -ne 0) { throw 'Could not prepare the idempotent rescale assignments.' }
        }
        & wsl.exe -d EcoStreamUbuntu -- k3d image import $image -c ecostream
        if ($LASTEXITCODE -ne 0) { throw 'Could not import the tested idempotent workload image.' }
        Invoke-StudyBatch idempotent-rescale --count 4 $image
        $report = Join-Path $plan 'observed-checks.json'
        if (-not (Test-Path -LiteralPath $report)) {
            & $python -m ecostream.cli observed-checks (Join-Path $plan 'runs') --output $report
            if ($LASTEXITCODE -ne 0) { throw 'Could not verify and report the idempotent rescale checks.' }
        }
        Save-ReplayAudit $plan
        Write-Milestone 'Idempotent rescale checks and replay audit are ready for review.'
    } elseif ($Stage -eq 'Stress') {
        $plan = Join-Path $campaign 'adaptive-pressure'
        if (-not (Test-Path -LiteralPath (Join-Path $plan 'order.json'))) {
            & $python -m ecostream.cli plan config/experiments/gemma-adaptive-pressure-check.yaml `
                config/experiments/gemma-adaptive-pressure-settings.yaml $plan
            if ($LASTEXITCODE -ne 0) { throw 'Could not prepare the worker-pressure assignments.' }
        }
        Invoke-StudyBatch adaptive-pressure --count 4 'ecostream/workloads:study-r3-idempotent'
        $report = Join-Path $plan 'observed-checks.json'
        if (-not (Test-Path -LiteralPath $report)) {
            & $python -m ecostream.cli observed-checks (Join-Path $plan 'runs') --output $report
            if ($LASTEXITCODE -ne 0) { throw 'Could not verify and report the worker-pressure checks.' }
        }
        Save-ReplayAudit $plan
        Write-Milestone 'Worker-pressure checks and replay audit are ready for review.'
    } elseif ($Stage -eq 'Tune') {
        foreach ($name in @('fixed-tuning-base', 'fixed-tuning')) {
            $plan = Join-Path $campaign $name
            if (-not (Test-Path -LiteralPath (Join-Path $plan 'order.json'))) {
                & $python -m ecostream.cli plan config/experiments/gemma-fixed-tuning.yaml `
                    "config/experiments/gemma-$name-settings.yaml" $plan
                if ($LASTEXITCODE -ne 0) { throw 'Could not prepare the fixed-policy tuning assignments.' }
            }
            Invoke-StudyBatch $name --count 6 'ecostream/workloads:study-r3-idempotent'
        }
        & $python research/runs/prepare-gemma-study.py fit-fixed
        if ($LASTEXITCODE -ne 0) { throw 'Could not select the fixed policy from the matched trials.' }
        Write-Milestone 'The matched fixed-policy tuning results are ready.'
    } elseif ($Stage -eq 'Sweep') {
        $plan = Join-Path $campaign 'adaptive-development-sweep'
        if (-not (Test-Path -LiteralPath (Join-Path $plan 'order.json'))) {
            & $python -m ecostream.cli plan config/experiments/gemma-adaptive-development-sweep.yaml `
                config/experiments/gemma-adaptive-rescale-settings.yaml $plan
            if ($LASTEXITCODE -ne 0) { throw 'Could not prepare the six-scenario development sweep.' }
        }
        Invoke-StudyBatch adaptive-development-sweep --count 12 'ecostream/workloads:study-r3-idempotent'
        $report = Join-Path $plan 'observed-checks.json'
        if (-not (Test-Path -LiteralPath $report)) {
            & $python -m ecostream.cli observed-checks (Join-Path $plan 'runs') --output $report
            if ($LASTEXITCODE -ne 0) { throw 'Could not verify and report the six-scenario sweep.' }
        }
        Save-ReplayAudit $plan
        Write-Milestone 'The six-scenario operational development sweep is ready for calibration review.'
    } elseif ($Stage -in @('Bracket', 'RepeatPressure')) {
        $command = 'plan-bracket'
        $names = @('adaptive-pressure-80', 'adaptive-pressure-85')
        $count = 2
        if ($Stage -eq 'RepeatPressure') {
            $command = 'plan-pressure-repeat'
            $names = @('adaptive-pressure-85-repeat')
            $count = 4
        }
        & $python research/runs/prepare-gemma-study.py $command
        if ($LASTEXITCODE -ne 0) { throw 'Could not prepare the intermediate worker-pressure assignments.' }
        foreach ($name in $names) {
            $plan = Join-Path $campaign $name
            Invoke-StudyBatch $name --count $count 'ecostream/workloads:study-r3-idempotent'
            $report = Join-Path $plan 'observed-checks.json'
            if (-not (Test-Path -LiteralPath $report)) {
                & $python -m ecostream.cli observed-checks (Join-Path $plan 'runs') --output $report
                if ($LASTEXITCODE -ne 0) { throw "Could not verify $name worker-pressure checks." }
            }
            Save-ReplayAudit $plan
        }
        Write-Milestone "$Stage worker-pressure outcomes are ready for calibration review."
    } elseif ($Stage -eq 'DeadlineDiagnostic') {
        & $python research/runs/prepare-gemma-study.py plan-deadline-diagnostic
        if ($LASTEXITCODE -ne 0) { throw 'Could not prepare the diagnostic comparison.' }
        Invoke-StudyBatch deadline-diagnostic --count 24 'ecostream/workloads:study-r3-idempotent'
        & $python research/runs/prepare-gemma-study.py report-deadline
        if ($LASTEXITCODE -ne 0) { throw 'Could not verify and report the diagnostic comparison.' }
        Write-Milestone 'The 24-run diagnostic comparison is ready for the supervisor.'
    } elseif ($Stage -eq 'ActionProfiles') {
        $plan = Join-Path $campaign 'main-action-development'
        if (-not (Test-Path -LiteralPath (Join-Path $plan 'order.json'))) {
            & $python -m ecostream.cli plan config/experiments/gemma-main-action-development.yaml `
                config/experiments/gemma-main-action-development-settings.yaml $plan
            if ($LASTEXITCODE -ne 0) { throw 'Could not prepare the main action development assignments.' }
        }
        Invoke-StudyBatch main-action-development --count 16 'ecostream/workloads:study-r3-idempotent'
        & $python -m ecostream.cli observed-checks (Join-Path $plan 'runs') `
            --output (Join-Path $plan 'observed-checks.json')
        if ($LASTEXITCODE -ne 0) { throw 'Could not verify the main action development assignments.' }
        Save-ReplayAudit $plan
        Write-Milestone 'The rescale profiles for the two candidate ablation scenarios are ready.'
    } elseif ($Stage -eq 'ParallelComparison') {
        & (Join-Path $PSScriptRoot 'compare-parallel-testbeds.ps1')
        Write-Milestone 'The solo and concurrent second-testbed measurements are ready for review.'
    } elseif ($actionStages.ContainsKey($Stage)) {
        $batch = $actionStages[$Stage]
        $name = $batch.Name
        $count = $batch['Count']
        $settings = 'config/experiments/gemma-main-action-development-settings.yaml'
        if ($batch.Calibration) {
            $settings = 'config/experiments/gemma-action-calibration-settings.yaml'
        }
        if ($batch.Settings) {
            $settings = $batch.Settings
        }
        $plan = Join-Path $campaign $name
        if (-not (Test-Path -LiteralPath (Join-Path $plan 'order.json'))) {
            if ($batch.FixedPlan) { throw "The assignments must be locked before launching $name." }
            & $python -m ecostream.cli plan "config/experiments/gemma-$name.yaml" $settings $plan
            if ($LASTEXITCODE -ne 0) { throw "Could not prepare $name." }
        }
        if ($batch.Context) {
            Invoke-NativeTransportCheck $name $count -Context $batch.Context -Prometheus $batch.Prometheus
        } elseif ($batch.Native) {
            Invoke-NativeTransportCheck $name $count
        } else {
            Invoke-StudyBatch $name --count $count 'ecostream/workloads:study-r3-idempotent'
        }
        & $python -m ecostream.cli observed-checks (Join-Path $plan 'runs') `
            --output (Join-Path $plan 'observed-checks.json')
        if ($LASTEXITCODE -ne 0) { throw "Could not verify $name." }
        if ($batch.Qualification) {
            & $python research/runs/prepare-main-parallel.py report
            if ($LASTEXITCODE -ne 0) { throw 'Could not verify the main testbed qualification comparison.' }
        } elseif ($batch.ReleaseCalibration) {
            & $python research/runs/prepare-main-calibration.py report
            if ($LASTEXITCODE -ne 0) { throw 'Could not export the full-study profiles.' }
        } elseif ($batch.FixedPlan -and -not $batch.SinkFollowup) {
            & $python research/runs/prepare-deadline-rescale.py report
            if ($LASTEXITCODE -ne 0) { throw 'Could not assemble the verified deadline comparison.' }
        }
        Write-Milestone "The $name results are ready for review."
    } elseif ($Stage -in @('MainPart1', 'MainPart2')) {
        $mode = & $python research/runs/prepare-main-parallel.py prepare-dispatch | Select-Object -Last 1
        if ($LASTEXITCODE -ne 0 -or $mode -ne 'parallel') { throw 'Main part requires approved parallel dispatch.' }
        $part = [int]$Stage[-1].ToString()
        if ($part -eq 1) {
            Invoke-NativeTransportCheck main 1 -Option '--part' -RunFolder 'runs-part-1'
            & $python research/runs/prepare-gemma-study.py report-main --part 1
            if ($LASTEXITCODE -ne 0) { throw 'Could not verify main study part 1.' }
        } else {
            Wait-MainInterpreter
            Invoke-NativeTransportCheck main 2 -Option '--part' -RunFolder 'runs-part-2' `
                -Context 'k3d-ecostream-lane-b' -Prometheus 'http://127.0.0.1:19092'
        }
    } else {
        $mode = & $python research/runs/prepare-main-parallel.py prepare-dispatch | Select-Object -Last 1
        if ($LASTEXITCODE -ne 0 -or $mode -notin @('serial', 'parallel')) { throw 'Main protocol did not pass validation.' }
        if ($mode -eq 'parallel') {
            $shell = (Get-Process -Id $PID).Path
            $children = foreach ($part in 1,2) {
                $log = Join-Path $campaign "main-part-$part-$(Get-Date -Format yyyyMMdd-HHmmss-fff)"
                Start-Process -FilePath $shell -ArgumentList @(
                    '-NoProfile','-File',('"{0}"' -f $PSCommandPath),'-Stage',"MainPart$part"
                ) -WorkingDirectory $PWD -WindowStyle Hidden -RedirectStandardOutput "$log.stdout.log" `
                    -RedirectStandardError "$log.stderr.log" -PassThru
            }
            foreach ($child in $children) { $child.WaitForExit() }
            if ($children.ExitCode -ne 0) { throw 'At least one main dispatcher requires recovery.' }
            & $python research/runs/prepare-gemma-study.py report-main --part 2
            if ($LASTEXITCODE -ne 0) { throw 'Could not verify the combined main study.' }
            Write-Milestone 'Both main parts are ready.'
        } else {
            Open-StudyServices
            foreach ($part in 1,2) {
                Invoke-StudyBatch main --part $part 'ecostream/workloads:study-r3-idempotent'
                & $python research/runs/prepare-gemma-study.py report-main --part $part
                if ($LASTEXITCODE -ne 0) { throw "Could not verify main study part $part." }
                Write-Milestone "Main part $part results are ready."
            }
        }
    }
} catch {
    Write-Milestone "Stopped. $($_.Exception.Message)"
    throw
}
