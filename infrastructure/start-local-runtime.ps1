[CmdletBinding()]
param(
    [string]$Distro = "EcoStreamUbuntu",
    [string]$Cluster = "ecostream"
)

$ErrorActionPreference = "Stop"
$repoRoot = Split-Path -Parent $PSScriptRoot
$pidDirectory = Join-Path $repoRoot ".tools\wsl"
$pidPath = Join-Path $pidDirectory "ecostream-keepalive.pid"
New-Item -ItemType Directory -Path $pidDirectory -Force | Out-Null

if (Test-Path -LiteralPath $pidPath) {
    $recordedPid = [int](Get-Content -Raw -LiteralPath $pidPath)
    $recordedProcess = Get-Process -Id $recordedPid -ErrorAction SilentlyContinue
    if ($recordedProcess -and $recordedProcess.ProcessName -eq "wsl") {
        Write-Output "WSL keepalive already running (PID $recordedPid)."
    } else {
        Remove-Item -LiteralPath $pidPath -Force
    }
}

if (-not (Test-Path -LiteralPath $pidPath)) {
    $keepalive = Start-Process -FilePath "wsl.exe" `
        -ArgumentList @("-d", $Distro, "--", "sleep", "infinity") `
        -WindowStyle Hidden -PassThru
    Set-Content -LiteralPath $pidPath -Value $keepalive.Id -Encoding ascii
    Write-Output "Started WSL keepalive (PID $($keepalive.Id))."
}

& wsl.exe -d $Distro -- bash -lc "k3d cluster start '$Cluster'"
if ($LASTEXITCODE -ne 0) {
    throw "k3d failed to start cluster '$Cluster'."
}

& wsl.exe -d $Distro -- kubectl wait --for=condition=Ready nodes --all --timeout=90s
if ($LASTEXITCODE -ne 0) {
    throw "Kubernetes node readiness check failed."
}

& wsl.exe -d $Distro -- kubectl get nodes -o wide
& wsl.exe -d $Distro -- kubectl -n ecostream rollout status statefulset/kafka --timeout=90s
if ($LASTEXITCODE -ne 0) { throw "Kafka did not become ready." }
& wsl.exe -d $Distro -- kubectl -n ecostream rollout status deployment/flink-kubernetes-operator --timeout=90s
if ($LASTEXITCODE -ne 0) { throw "The Flink operator did not become ready." }
& wsl.exe -d $Distro -- kubectl -n ecostream rollout status deployment/prometheus --timeout=90s
if ($LASTEXITCODE -ne 0) { throw "Prometheus did not become ready." }
