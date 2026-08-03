<#
.SYNOPSIS
  thorip Windows entry point. Runs the Linux build pipeline via Docker or WSL2.

.DESCRIPTION
  The host for this project is Windows 11 with no meson, ninja, NDK or clang
  (PROJECT_BRIEF section 4). Cross-compiling Turnip needs a Linux environment,
  so this script does not attempt to build anything itself: it forwards to
  scripts/build.sh inside a container (preferred, deterministic) or WSL2.

  Every argument after -Backend / -Rebuild is passed straight through to
  scripts/build.sh, so all of its flags work unchanged:

    .\scripts\thorip.ps1 --baseline
    .\scripts\thorip.ps1 --with=0101
    .\scripts\thorip.ps1 --only=0105 --jobs=8
    .\scripts\thorip.ps1 -Backend wsl --verify-patches

.PARAMETER Backend
  docker (default) | wsl | auto

.PARAMETER Rebuild
  Force a rebuild of the container image before building.

.PARAMETER OutDir
  Where to write build artifacts. They are deliberately OUTSIDE the repo, because
  PROJECT_BRIEF section 7 sanctions only six directories in the repo root.
  Defaults to a sibling of the repo, or $env:THORIP_OUT if set.

.PARAMETER Tests
  Run the offline validation harness (tests/) instead of a build. This needs no
  container: it is pure Python and runs on the Windows host.
#>
[CmdletBinding()]
param(
    [ValidateSet('docker', 'wsl', 'auto')]
    [string]$Backend = 'auto',
    [string]$OutDir = '',
    [switch]$Rebuild,
    [switch]$Tests,
    [Parameter(ValueFromRemainingArguments = $true)]
    [string[]]$BuildArgs = @()
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

$RepoRoot = Split-Path -Parent (Split-Path -Parent $PSCommandPath)
$ImageTag = 'thorip:pinned'
$VolumeName = 'thorip-work'

function Write-Step { param([string]$Message) Write-Host "==> $Message" -ForegroundColor Cyan }
function Write-Ok   { param([string]$Message) Write-Host "  ok $Message" -ForegroundColor Green }
function Fail       { param([string]$Message) Write-Host "error: $Message" -ForegroundColor Red; exit 1 }

function Test-Tool {
    param([string]$Name)
    $cmd = Get-Command $Name -ErrorAction SilentlyContinue
    if ($null -eq $cmd) { return $false }
    return $true
}

# --- offline test harness: no Linux needed ---------------------------------
if ($Tests) {
    Write-Step 'running offline validation harness (no container required)'
    $py = $null
    foreach ($candidate in @('python', 'python3', 'py')) {
        if (Test-Tool $candidate) { $py = $candidate; break }
    }
    if ($null -eq $py) { Fail 'no Python 3 found on PATH. Install Python 3 to run tests.' }
    Push-Location $RepoRoot
    try {
        & $py (Join-Path $RepoRoot 'tests\run_tests.py')
        if ($LASTEXITCODE -ne 0) { Fail "test harness failed with exit code $LASTEXITCODE" }
    } finally { Pop-Location }
    Write-Ok 'all offline checks passed'
    exit 0
}

# --- pick a backend --------------------------------------------------------
$haveDocker = Test-Tool 'docker'
$haveWsl = Test-Tool 'wsl'

if ($Backend -eq 'auto') {
    if ($haveDocker) { $Backend = 'docker' }
    elseif ($haveWsl) { $Backend = 'wsl' }
    else {
        Fail @"
neither docker nor wsl was found on PATH.

Install ONE of these, then re-run:
  * Docker Desktop with the WSL2 backend  (recommended - the container pins the
    whole toolchain by digest, so builds are reproducible)
  * WSL2 with a Debian/Ubuntu distro      (then inside it: sudo apt install git
    curl unzip zip python3-pip, and pip install meson ninja mako)

To only validate the repo without building, run:
  .\scripts\thorip.ps1 -Tests
"@
    }
}
Write-Step "backend: $Backend"

# --- docker ----------------------------------------------------------------
if ($Backend -eq 'docker') {
    if (-not $haveDocker) { Fail 'docker was requested but is not on PATH.' }

    & docker info *> $null
    if ($LASTEXITCODE -ne 0) {
        Fail 'the docker CLI is present but the daemon is not reachable. Start Docker Desktop and retry.'
    }

    $imageExists = $false
    & docker image inspect $ImageTag *> $null
    if ($LASTEXITCODE -eq 0) { $imageExists = $true }

    if ($Rebuild -or -not $imageExists) {
        Write-Step "building image $ImageTag (pinned by base-image digest)"
        & docker build -f (Join-Path $RepoRoot 'scripts\Dockerfile') -t $ImageTag (Join-Path $RepoRoot 'scripts')
        if ($LASTEXITCODE -ne 0) { Fail 'docker build failed' }
        Write-Ok "image $ImageTag ready"
    } else {
        Write-Ok "reusing existing image $ImageTag (pass -Rebuild to refresh)"
    }

    # A named volume holds the NDK download and the Mesa clone so repeated runs
    # do not re-fetch ~750 MiB.
    & docker volume inspect $VolumeName *> $null
    if ($LASTEXITCODE -ne 0) {
        & docker volume create $VolumeName *> $null
        Write-Ok "created cache volume $VolumeName"
    }

    # Artifacts live OUTSIDE the repo (PROJECT_BRIEF section 7 sanctions only six
    # directories in the root), so a second bind mount is needed or the user
    # would never see the .adpkg.zip. Default is a sibling of the repo so it stays
    # easy to find on Windows; override with -OutDir or $env:THORIP_OUT.
    if ([string]::IsNullOrWhiteSpace($OutDir)) {
        if (-not [string]::IsNullOrWhiteSpace($env:THORIP_OUT)) {
            $OutDir = $env:THORIP_OUT
        } else {
            $OutDir = Join-Path (Split-Path -Parent $RepoRoot) 'thorip-out'
        }
    }
    if (-not (Test-Path $OutDir)) { New-Item -ItemType Directory -Force $OutDir | Out-Null }
    $OutDir = (Resolve-Path $OutDir).Path
    Write-Ok "artifacts will be written to $OutDir"

    $dockerArgs = @(
        'run', '--rm', '-it',
        '-v', "$($RepoRoot):/repo",
        '-v', "$($VolumeName):/thorip-work",
        '-v', "$($OutDir):/thorip-out",
        '-w', '/repo',
        '-e', 'THORIP_WORK=/thorip-work',
        '-e', 'THORIP_OUT=/thorip-out',
        $ImageTag, 'scripts/build.sh'
    ) + $BuildArgs

    Write-Step ("docker " + ($dockerArgs[1..($dockerArgs.Length - 1)] -join ' '))
    & docker @dockerArgs
    if ($LASTEXITCODE -ne 0) { Fail "build failed with exit code $LASTEXITCODE" }
    Write-Host ''
    Write-Host "Artifacts (.adpkg.zip, libvulkan_freedreno.so, MANIFEST.txt):" -ForegroundColor Cyan
    Write-Host "  $OutDir" -ForegroundColor White
    Write-Ok 'build finished'
    exit 0
}

# --- wsl -------------------------------------------------------------------
if ($Backend -eq 'wsl') {
    if (-not $haveWsl) { Fail 'wsl was requested but is not on PATH.' }

    & wsl.exe -e true *> $null
    if ($LASTEXITCODE -ne 0) {
        Fail 'wsl is present but no working distro responded. Run "wsl --install -d Debian" first.'
    }

    # Translate the Windows repo path to its /mnt/... form inside WSL.
    $wslPath = (& wsl.exe wslpath -a ($RepoRoot -replace '\\', '/')).Trim()
    if ([string]::IsNullOrWhiteSpace($wslPath)) { Fail 'could not translate the repo path via wslpath' }
    Write-Ok "repo visible inside WSL at $wslPath"

    Write-Host ''
    Write-Host 'NOTE: building on /mnt/c is slow and, on some WSL setups, breaks' -ForegroundColor Yellow
    Write-Host '      file permissions that meson relies on. If the build fails in' -ForegroundColor Yellow
    Write-Host '      an odd way, clone the repo inside the WSL filesystem instead,' -ForegroundColor Yellow
    Write-Host '      or use the docker backend.' -ForegroundColor Yellow
    Write-Host ''

    $inner = "cd '$wslPath' && exec scripts/build.sh " + ($BuildArgs -join ' ')
    & wsl.exe -e bash -lc $inner
    if ($LASTEXITCODE -ne 0) { Fail "build failed with exit code $LASTEXITCODE" }
    Write-Ok 'build finished; the build printed the absolute artifact path above'
    exit 0
}
