param([string]$ExpectedHead = "")
$ErrorActionPreference = "Stop"
$Repo = Split-Path -Parent $PSScriptRoot
$Release = Join-Path $Repo "release"
New-Item -ItemType Directory -Force -Path $Release | Out-Null
$Stamp = Get-Date -Format "yyyyMMdd-HHmmss-fff"
$Log = Join-Path $Release "build-$Stamp.log"
$Manifest = Join-Path $Release "build-$Stamp.json"
. (Join-Path $PSScriptRoot "build_lock.ps1")
try {
    $Lease = Enter-NikioBuildLock $Repo
} catch [System.IO.IOException] {
    Write-Host "Another combined build is running." -ForegroundColor Yellow
    exit 75
}
try {
Start-Transcript -Path $Log
$ReportSha = ""; $ReportVersion = ""; $ReportStage = "preflight"; $ReportCode = 1
$EvidenceDir = ""
Push-Location $Repo
try {
    if (Get-Process -Name NikioCam,CamDroid -ErrorAction SilentlyContinue) { exit 75 }
    if ($ExpectedHead) {
        if ($ExpectedHead -notmatch '^[0-9a-f]{40}$') { throw "Invalid expected SHA." }
        if (Get-Process -Name NikioCam,CamDroid -ErrorAction SilentlyContinue) { exit 75 }
        $Branch = & git branch --show-current
        if ($LASTEXITCODE -ne 0 -or $Branch -ne "main") { throw "Checkout must be on main." }
        $DirtyCheck = & git status --porcelain --untracked-files=no
        if ($LASTEXITCODE -ne 0 -or $DirtyCheck) { throw "Tracked local changes; not overwriting." }
        & git fetch origin main
        if ($LASTEXITCODE -ne 0) { throw "git fetch failed." }
        $Fetched = & git rev-parse FETCH_HEAD
        if ($LASTEXITCODE -ne 0 -or $Fetched -ne $ExpectedHead) { throw "Origin changed; next SHA will be checked." }
        & git merge --ff-only $ExpectedHead
        if ($LASTEXITCODE -ne 0) { throw "Fast-forward failed; local changes preserved." }
    } else {
        & git pull --ff-only
        if ($LASTEXITCODE -ne 0) { throw "git pull nieudany. Nie nadpisuje lokalnych zmian." }
    }
    $Head = & git rev-parse HEAD
    if ($LASTEXITCODE -ne 0 -or -not $Head) { throw "Nie mozna odczytac HEAD." }
    $Head = $Head.Trim()
    if ($ExpectedHead -and $Head -ne $ExpectedHead) { throw "HEAD differs from expected SHA; not building." }
    $VersionMatch = [regex]::Match((Get-Content -Raw "app\build.gradle"), "versionName\s+\x27([^\x27]+)\x27")
    $ReceiverMatch = [regex]::Match((Get-Content -Raw "windows\receiver\receiver.py"), 'APP_VERSION = "([^"]+)"')
    if (-not $VersionMatch.Success -or -not $ReceiverMatch.Success -or $VersionMatch.Groups[1].Value -ne ($ReceiverMatch.Groups[1].Value + "-nikio")) {
        throw "Niezgodne wersje Android i Windows."
    }
    $Changes = & git status --porcelain --untracked-files=no
    if ($LASTEXITCODE -ne 0) { throw "Nie mozna sprawdzic zmian lokalnych." }
    $Dirty = [bool]$Changes
    . (Join-Path $PSScriptRoot "builder_report.ps1")
    if (-not $Dirty) { $ReportSha = $Head; $ReportVersion = $VersionMatch.Groups[1].Value }
    try {
        $candidate = Join-Path $Release ("build-tests-" + $Stamp)
        New-Item -ItemType Directory -Path $candidate -ErrorAction Stop | Out-Null
        $EvidenceDir = $candidate
    } catch { Write-Warning "Liczniki testow niedostepne; testy beda wykonane." }
    Write-Host "HEAD: $Head; tracked changes: $Dirty"
    & (Join-Path $PSScriptRoot "test_build_scripts.ps1")
    $ReportStage = "android"
    & (Join-Path $PSScriptRoot "build_android_package.ps1") -BuildLease $Lease.Stream -EvidenceDir $EvidenceDir
    if ($LASTEXITCODE -ne 0) { $ReportCode = $LASTEXITCODE; throw "Build Android nieudany." }
    $ReportStage = "setup"
    if (-not (Test-Path "windows\receiver\.venv\Scripts\python.exe")) {
        & (Join-Path $Repo "windows\receiver\setup_windows.ps1") -BuildLease $Lease.Stream
        if ($LASTEXITCODE -ne 0) { $ReportCode = $LASTEXITCODE; throw "Setup Windows nieudany." }
    }
    $ReportStage = "deployment-tests"
    & (Join-Path $Repo "windows\receiver\.venv\Scripts\python.exe") -m unittest discover -s (Join-Path $PSScriptRoot ".") -p test_builder_android.py
    if ($LASTEXITCODE -ne 0) { $ReportCode = $LASTEXITCODE; throw "Android deployment policy tests failed." }
    & (Join-Path $Repo "windows\receiver\.venv\Scripts\python.exe") -m unittest discover -s $PSScriptRoot -p test_update_guard.py
    if ($LASTEXITCODE -ne 0) { $ReportCode = $LASTEXITCODE; throw "USB update guard tests failed." }
    & (Join-Path $Repo "windows\receiver\.venv\Scripts\python.exe") -m unittest discover -s $PSScriptRoot -p test_obs_deploy.py
    if ($LASTEXITCODE -ne 0) { $ReportCode = $LASTEXITCODE; throw "OBS deployment tests failed." }
    & (Join-Path $Repo "windows\receiver\.venv\Scripts\python.exe") -m unittest discover -s $PSScriptRoot -p test_obs_recovery.py
    if ($LASTEXITCODE -ne 0) { $ReportCode = $LASTEXITCODE; throw "OBS recovery tests failed." }
    & (Join-Path $Repo "windows\receiver\.venv\Scripts\python.exe") -m unittest discover -s $PSScriptRoot -p test_release_signing.py
    if ($LASTEXITCODE -ne 0) { $ReportCode = $LASTEXITCODE; throw "Production APK verification tests failed." }
    & (Join-Path $Repo "windows\receiver\.venv\Scripts\python.exe") -m unittest discover -s $PSScriptRoot -p test_installer_policy.py
    if ($LASTEXITCODE -ne 0) { $ReportCode = $LASTEXITCODE; throw "Installer source policy tests failed." }
    & (Join-Path $Repo "windows\receiver\.venv\Scripts\python.exe") -m unittest discover -s $PSScriptRoot -p test_obs_process_policy.py
    if ($LASTEXITCODE -ne 0) { $ReportCode = $LASTEXITCODE; throw "OBS process inspection tests failed." }
    & (Join-Path $Repo "windows\receiver\.venv\Scripts\python.exe") -m unittest discover -s $PSScriptRoot -p test_android_outcome.py
    if ($LASTEXITCODE -ne 0) { $ReportCode = $LASTEXITCODE; throw "Android installation outcome tests failed." }
    $ReportStage = "windows"
    & (Join-Path $Repo "windows\receiver\build_exe.ps1") -BuildLease $Lease.Stream -EvidenceDir $EvidenceDir
    if ($LASTEXITCODE -ne 0) { $ReportCode = $LASTEXITCODE; throw "Build Windows nieudany." }
    $ReportStage = "manifest"
    $FinalHead = & git rev-parse HEAD
    if ($LASTEXITCODE -ne 0 -or $FinalHead -ne $Head) { throw "HEAD changed during build; no manifest published." }
    $Match = [regex]::Match((Get-Content -Raw "app\build.gradle"), "versionName\s+\x27([^\x27]+)\x27")
    if (-not $Match.Success) { throw "Brak versionName." }
    $Version = $Match.Groups[1].Value
    $Apk = Join-Path $Release "NikioCam-Android-v$Version-debug.apk"
    $Exe = Join-Path $Repo "windows\receiver\dist\NikioCam\NikioCam.exe"
    if (-not (Test-Path $Apk) -or -not (Test-Path $Exe)) { throw "Brak artefaktu." }
    $Result = [ordered]@{
        version = $Version
        git_head = $Head
        tracked_changes = $Dirty
        built_at = (Get-Date).ToString("o")
        apk = [ordered]@{ file = (Split-Path -Leaf $Apk); sha256 = (Get-FileHash $Apk -Algorithm SHA256).Hash }
        exe = [ordered]@{ file = "windows/receiver/dist/NikioCam/NikioCam.exe"; sha256 = (Get-FileHash $Exe -Algorithm SHA256).Hash }
        device_test = "pending"
    }
    # A clean DEV must have an integrity receipt before success or deployment.
    # This is an artifact gate, not optional network/report delivery.
    if ($ReportSha) {
        $current = & git rev-parse HEAD
        if ($LASTEXITCODE -ne 0 -or $current -cne $ReportSha) { throw "SHA changed" }
        $dirtyNow = & git status --porcelain --untracked-files=no
        if ($LASTEXITCODE -ne 0 -or $dirtyNow) { throw "Tracked changes" }
        & (Join-Path $Repo "windows\receiver\.venv\Scripts\python.exe") (Join-Path $PSScriptRoot "release_integrity.py") record $Repo $ReportSha $ReportVersion
        if ($LASTEXITCODE -ne 0) { $ReportCode = $LASTEXITCODE; throw "DEV integrity receipt failed; APK/EXE retained, RELEASE blocked." }
    }
    $TempManifest = "$Manifest.tmp"
    $Result | ConvertTo-Json -Depth 4 | Set-Content -Encoding UTF8 $TempManifest
    [IO.File]::Move($TempManifest, $Manifest)
    if ($ReportSha) {
        Save-NikioReport $Repo "DEV" $ReportSha $ReportVersion $ReportStage "success" 0 $EvidenceDir
    }
    Write-Host "OK: $Manifest" -ForegroundColor Green
} catch [System.OperationCanceledException] {
    Write-Host $_.Exception.Message -ForegroundColor Yellow
    exit 75
} catch {
    if ($ReportSha) { Save-NikioReport $Repo "DEV" $ReportSha $ReportVersion $ReportStage "failed" $ReportCode $EvidenceDir }
    throw
} finally {
    if ($EvidenceDir) { Remove-Item -LiteralPath $EvidenceDir -Recurse -Force -ErrorAction SilentlyContinue }
    Pop-Location
    Stop-Transcript
}
} finally {
    Exit-NikioBuildLock $Lease
}
