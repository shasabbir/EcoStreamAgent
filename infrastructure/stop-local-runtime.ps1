[CmdletBinding()]
param(
    [string]$Distro = "EcoStreamUbuntu",
    [string]$Cluster = "ecostream"
)

$ErrorActionPreference = "Stop"
$repoRoot = Split-Path -Parent $PSScriptRoot
$pidPath = Join-Path $repoRoot ".tools\wsl\ecostream-keepalive.pid"

& wsl.exe -d $Distro -- bash -lc "k3d cluster stop '$Cluster'"
if ($LASTEXITCODE -ne 0) {
    throw "k3d failed to stop cluster '$Cluster'."
}

if (Test-Path -LiteralPath $pidPath) {
    $recordedPid = [int](Get-Content -Raw -LiteralPath $pidPath)
    $recordedProcess = Get-Process -Id $recordedPid -ErrorAction SilentlyContinue
    if ($recordedProcess -and $recordedProcess.ProcessName -eq "wsl") {
        Stop-Process -Id $recordedPid
        Write-Output "Stopped WSL keepalive (PID $recordedPid)."
    }
    Remove-Item -LiteralPath $pidPath -Force
}
