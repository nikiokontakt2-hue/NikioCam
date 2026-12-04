param([switch]$Recover, [string]$ExpectedHead = "", [switch]$MigrateLegacy)
if ($Recover -and $MigrateLegacy) { throw "Choose recovery or migration." }
$ErrorActionPreference = "Stop"
$Repo = Split-Path -Parent $PSScriptRoot
. (Join-Path $PSScriptRoot "build_lock.ps1")
try { $Lease = Enter-NikioBuildLock $Repo } catch [System.IO.IOException] { exit 75 }
$Stage = $null
try {
    if (Get-Process -Name obs64,obs32,obs,NikioCam,CamDroid -ErrorAction SilentlyContinue) { exit 75 }
    $Python = Join-Path $Repo "windows\receiver\.venv\Scripts\python.exe"
    if (-not (Test-Path -LiteralPath $Python)) { throw "Build DEV first." }
    $Target = Join-Path $env:ProgramData "obs-studio"
    if ($ExpectedHead) {
        $Current = & git -C $Repo rev-parse HEAD
        if ($LASTEXITCODE -ne 0 -or $Current -cne $ExpectedHead) { exit 75 }
    }
    if ($Recover) {
        & $Python (Join-Path $PSScriptRoot "obs_deploy.py") $Target $Target --recover
        exit $LASTEXITCODE
    }
    $Head = & git -C $Repo rev-parse HEAD
    if ($LASTEXITCODE -ne 0 -or $Head -notmatch '^[0-9a-f]{40}$') { throw "Invalid HEAD." }
    $Dirty = & git -C $Repo status --porcelain --untracked-files=no
    if ($LASTEXITCODE -ne 0 -or $Dirty) { throw "Clean checkout required." }
    $Dev = Get-Content -Raw -LiteralPath (Join-Path $Repo "release\last-success-DEV.json") | ConvertFrom-Json
    if ($Dev.sha -cne $Head -or $Dev.result -ne "success" -or $Dev.mode -ne "DEV" -or $Dev.code -ne 0) { throw "Current successful DEV required." }
    & $Python (Join-Path $PSScriptRoot "dev_completion.py") verify $Repo $Head $Dev.version
    if ($LASTEXITCODE -ne 0) { throw "Current DEV completion required." }
    if (-not (Test-Path -LiteralPath (Join-Path $Target "plugins") -PathType Container)) { throw "OBS plugin directory missing." }
    $Stage = Join-Path $Repo ("release\obs-deploy-" + [Guid]::NewGuid().ToString("N"))
    $Bin = Join-Path $Stage "bin\64bit"
    $Locale = Join-Path $Stage "data\locale"
    New-Item -ItemType Directory -Path $Bin,$Locale | Out-Null
    & (Join-Path $Repo "obs-plugin\build_windows.ps1") -BuildLease $Lease.Stream -OutputDirectory $Bin
    if ($LASTEXITCODE -ne 0) { throw "OBS build failed." }
    Copy-Item -LiteralPath (Join-Path $Repo "obs-plugin\data\locale\en-US.ini") -Destination $Locale
    $FinalHead = & git -C $Repo rev-parse HEAD
    if ($LASTEXITCODE -ne 0 -or $FinalHead -cne $Head) { throw "HEAD changed." }
    $Dirty = & git -C $Repo status --porcelain --untracked-files=no
    if ($LASTEXITCODE -ne 0 -or $Dirty) { throw "Source changed." }
    if (Get-Process -Name obs64,obs32,obs,NikioCam,CamDroid -ErrorAction SilentlyContinue) { exit 75 }
    $MigrationArgs = @()
    if ($MigrateLegacy) { $MigrationArgs += "--migrate-legacy" }
    & $Python (Join-Path $PSScriptRoot "obs_deploy.py") $Target $Stage @MigrationArgs
    exit $LASTEXITCODE
} finally {
    if ($Stage -and (Test-Path -LiteralPath $Stage)) { Remove-Item -LiteralPath $Stage -Recurse -Force -ErrorAction SilentlyContinue }
    Exit-NikioBuildLock $Lease
}
