param(
    [ValidateSet("Windows","Android")][string]$Mode = "Windows",
    [switch]$Update
)
$ErrorActionPreference = "Stop"
$Repo = Split-Path -Parent $PSScriptRoot
. (Join-Path $PSScriptRoot "build_lock.ps1")
try { $Lease = Enter-NikioBuildLock $Repo } catch [System.IO.IOException] {
    Write-Host "Another NikioCam build is running." -ForegroundColor Yellow
    exit 75
}
try {
    Push-Location $Repo
    try {
        if ($Mode -eq "Windows" -or $Update) { Assert-NikioReceiverIdle }
        if ($Update) {
            $Changes = & git status --porcelain --untracked-files=no
            if ($LASTEXITCODE -ne 0 -or $Changes) { throw "Tracked local changes; not overwriting." }
            & git pull --ff-only
            if ($LASTEXITCODE -ne 0) { throw "git pull failed." }
        }
        if ($Mode -eq "Android") {
            & (Join-Path $PSScriptRoot "build_android_package.ps1") -BuildLease $Lease.Stream
        } else {
            if (-not (Test-Path "windows\receiver\.venv\Scripts\python.exe")) {
                & (Join-Path $Repo "windows\receiver\setup_windows.ps1") -BuildLease $Lease.Stream
            }
            & (Join-Path $Repo "windows\receiver\build_exe.ps1") -BuildLease $Lease.Stream
        }
    } finally { Pop-Location }
} finally { Exit-NikioBuildLock $Lease }
