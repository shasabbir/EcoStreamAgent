[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'
$repo = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
Set-Location -LiteralPath $repo
$cluster = 'ecostream-lane-b'
$context = "k3d-$cluster"
$primaryContext = 'k3d-ecostream'
$distro = 'EcoStreamUbuntu'
$prometheusPort = 19092
$image = 'ecostream/workloads:study-r3-idempotent'
$study = Join-Path $repo 'artifacts/raw/gemma-study-20261211/secondary-testbed'
New-Item -ItemType Directory -Force $study | Out-Null

function Invoke-Linux {
    & wsl.exe -d $distro -- @args
    if ($LASTEXITCODE -ne 0) { throw "Secondary testbed command failed: $($args[0]) (exit $LASTEXITCODE)." }
}

function Write-SetupState([string]$Message) {
    $entry = "$(Get-Date -Format o) $Message"
    Add-Content -LiteralPath (Join-Path $study 'provisioning.log') -Value $entry
    Write-Output $entry
}

$lock = [IO.File]::Open((Join-Path $study '.provision.lock'), 'OpenOrCreate', 'ReadWrite', 'None')
try {
    $initialContext = (Invoke-Linux kubectl config current-context).Trim()
    $clusters = Invoke-Linux k3d cluster list -o json | ConvertFrom-Json
    if ($cluster -notin $clusters.name) {
        Write-SetupState 'Starting an isolated second cluster on this host.'
        Invoke-Linux k3d cluster create $cluster --image rancher/k3s:v1.31.5-k3s1 --servers 1 --agents 0 `
            --servers-memory 14g --api-port '127.0.0.1:6551' --k3s-arg '--disable=traefik,servicelb@server:*' `
            --kubeconfig-update-default=true --kubeconfig-switch-context=false --timeout 120s
    } else {
        Invoke-Linux k3d cluster start $cluster
    }
    if ((Invoke-Linux kubectl config current-context).Trim() -ne $initialContext) {
        throw 'The default kubeconfig context changed during provisioning.'
    }
    Invoke-Linux docker update --cpus 8 "k3d-$cluster-server-0"
    Invoke-Linux kubectl --context $context wait --for=condition=Ready nodes --all --timeout=90s

    $linuxRepo = (Invoke-Linux wslpath -u $repo.Replace('\', '/')).Trim()
    $linuxStudy = (Invoke-Linux wslpath -u $study.Replace('\', '/')).Trim()
    $settings = Invoke-Linux helm get values flink-kubernetes-operator --kube-context $primaryContext -n ecostream -o yaml
    [IO.File]::WriteAllLines((Join-Path $study 'operator-values.yaml'), [string[]]$settings)

    Write-SetupState 'Installing the pinned broker, monitoring and Flink operator on the second cluster.'
    Invoke-Linux kubectl --context $context apply -f "$linuxRepo/infrastructure/kafka/kafka.yaml"
    Invoke-Linux kubectl --context $context apply -f "$linuxRepo/infrastructure/monitoring/prometheus.yaml"
    Invoke-Linux kubectl --context $context apply -f "$linuxRepo/infrastructure/flink/prerequisites.yaml"
    $certManager = 'https://github.com/cert-manager/cert-manager/releases/download/v1.19.6/cert-manager.yaml'
    Invoke-Linux kubectl --context $context apply -f $certManager
    foreach ($deployment in @('cert-manager', 'cert-manager-cainjector', 'cert-manager-webhook')) {
        Invoke-Linux kubectl --context $context -n cert-manager rollout status "deployment/$deployment" --timeout=180s
    }
    Invoke-Linux helm upgrade --install flink-kubernetes-operator flink-kubernetes-operator `
        --kube-context $context -n ecostream --repo 'https://downloads.apache.org/flink/flink-kubernetes-operator-1.16.1/' `
        --version 1.16.1 --values "$linuxStudy/operator-values.yaml" --wait --timeout 180s

    Write-SetupState 'Importing the idempotent workload image into the second cluster.'
    Invoke-Linux nice -n 10 k3d image import $image -c $cluster
    Invoke-Linux kubectl --context $context -n ecostream rollout status statefulset/kafka --timeout=180s
    Invoke-Linux kubectl --context $context -n ecostream rollout status deployment/prometheus --timeout=180s
    $brokerReady = $false
    for ($attempt = 1; $attempt -le 3; $attempt++) {
        & wsl.exe -d $distro -- timeout 15s kubectl --context $context -n ecostream exec kafka-0 -- `
            /opt/kafka/bin/kafka-broker-api-versions.sh --bootstrap-server kafka.ecostream.svc:9092 2>$null | Out-Null
        if ($LASTEXITCODE -eq 0) { $brokerReady = $true; break }
        Start-Sleep -Seconds 3
    }
    if (-not $brokerReady) { throw 'Kafka on the second cluster did not respond.' }

    $forwardPidPath = Join-Path $study 'prometheus.pid'
    $forward = $null
    if (Test-Path -LiteralPath $forwardPidPath) {
        $idValue = [int](Get-Content -LiteralPath $forwardPidPath)
        $forward = Get-CimInstance Win32_Process -Filter "ProcessId = $idValue" | Where-Object {
            $_.Name -eq 'wsl.exe' -and $_.CommandLine -match ([regex]::Escape("--context $context")) -and
            $_.CommandLine -match ([regex]::Escape("${prometheusPort}:9090"))
        }
    }
    if (-not $forward) {
        if (Get-NetTCPConnection -State Listen -LocalPort $prometheusPort -ErrorAction SilentlyContinue) {
            throw "Port $prometheusPort is occupied by another process."
        }
        $process = Start-Process -FilePath 'wsl.exe' -ArgumentList @(
            '-d', $distro, '--', 'kubectl', '--context', $context, '-n', 'ecostream', 'port-forward',
            '--address', '127.0.0.1', 'svc/prometheus', "${prometheusPort}:9090"
        ) -WindowStyle Hidden -RedirectStandardOutput (Join-Path $study 'prometheus.stdout.log') `
            -RedirectStandardError (Join-Path $study 'prometheus.stderr.log') -PassThru
        Set-Content -LiteralPath $forwardPidPath -Value $process.Id -Encoding ascii
    }
    $metricsUrl = "http://127.0.0.1:$prometheusPort"
    $metricsReady = $false
    for ($attempt = 1; $attempt -le 15; $attempt++) {
        try {
            Invoke-RestMethod "$metricsUrl/-/ready" -TimeoutSec 2 | Out-Null
            $metricsReady = $true
            break
        } catch {
            Start-Sleep -Seconds 2
        }
    }
    if (-not $metricsReady) { throw 'The secondary Prometheus endpoint did not become ready.' }
    $ready = [ordered]@{
        context = $context
        prometheus = $metricsUrl
        workload_image = $image
        shared_host = $true
        server_memory_limit_gib = 14
        server_cpu_limit = 8
        ready_at = Get-Date -Format o
    }
    [IO.File]::WriteAllText((Join-Path $study 'testbed-ready.json'), ($ready | ConvertTo-Json))
    Write-SetupState 'The isolated second cluster and its monitoring endpoint passed infrastructure readiness.'
} catch {
    Write-SetupState "Provisioning stopped. $($_.Exception.Message)"
    throw
} finally {
    $lock.Dispose()
}
