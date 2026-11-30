[CmdletBinding()]
param(
    [string]$Distro = "EcoStreamUbuntu",
    [string]$Image = "ecostream/workloads:study"
)

$ErrorActionPreference = "Stop"
$projectRoot = Split-Path -Parent $PSScriptRoot
$projectJdk = Join-Path $projectRoot ".tools/jdk17/jdk-17.0.21.1+2"
$projectMaven = Join-Path $projectRoot ".tools/maven/apache-maven-3.9.16/bin/mvn.cmd"
if (Test-Path -LiteralPath $projectJdk) {
    $env:JAVA_HOME = $projectJdk
}
$maven = if (Test-Path -LiteralPath $projectMaven) { $projectMaven } else { "mvn" }
& $maven -f (Join-Path $projectRoot "workloads/pom.xml") package
if ($LASTEXITCODE -ne 0) { throw "Maven packaging failed." }

$workloadPath = (Join-Path $projectRoot "workloads").Replace('\', '/')
$linuxPath = & wsl.exe -d $Distro -- wslpath -a -u $workloadPath
if ($LASTEXITCODE -ne 0 -or -not $linuxPath) { throw "Could not resolve the WSL build path." }
& wsl.exe -d $Distro -- docker build --pull=false -t $Image $linuxPath
if ($LASTEXITCODE -ne 0) { throw "Workload image build failed." }
& wsl.exe -d $Distro -- k3d image import $Image -c ecostream
if ($LASTEXITCODE -ne 0) { throw "Workload image import failed." }
