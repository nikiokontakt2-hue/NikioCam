param([string]$ExpectedHead = "", [switch]$ResumeHost)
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
$RecoveryHold = Join-Path $Release "host-recovery.hold"
if ((Test-Path -LiteralPath $RecoveryHold) -and -not $ResumeHost) { exit 75 }
Start-Transcript -Path $Log
$ReportSha = ""; $ReportVersion = ""; $ReportStage = "preflight"; $ReportCode = 1
$EvidenceDir = ""
$ReportStep = "checkout"; $ReportClock = [Diagnostics.Stopwatch]::StartNew()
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
        $ReportStep = "git-fetch"
        & git fetch origin main
        if ($LASTEXITCODE -ne 0) { throw "git fetch failed." }
        $Fetched = & git rev-parse FETCH_HEAD
        if ($LASTEXITCODE -ne 0 -or $Fetched -ne $ExpectedHead) { throw "Origin changed; next SHA will be checked." }
        $ReportStep = "git-merge"
        & git merge --ff-only $ExpectedHead
        if ($LASTEXITCODE -ne 0) { throw "Fast-forward failed; local changes preserved." }
    } else {
        $ReportStep = "git-pull"
        & git pull --ff-only
        if ($LASTEXITCODE -ne 0) { throw "git pull nieudany. Nie nadpisuje lokalnych zmian." }
    }
    $ReportStep = "identity"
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
    if ($Dirty) { throw "Tracked local changes; clean DEV required." }
    . (Join-Path $PSScriptRoot "builder_report.ps1")
    if (-not $Dirty) { $ReportSha = $Head; $ReportVersion = $VersionMatch.Groups[1].Value }
    try {
        $candidate = Join-Path $Release ("build-tests-" + $Stamp)
        New-Item -ItemType Directory -Path $candidate -ErrorAction Stop | Out-Null
        $EvidenceDir = $candidate
    } catch { Write-Warning "Liczniki testow niedostepne; testy beda wykonane." }
    Write-Host "HEAD: $Head; tracked changes: $Dirty"
    Write-Host "NIKIO_VERSION $ReportVersion"
    Write-Host "NIKIO_STAGE DEV 1/6 Preflight i testy skryptow"
    $ReportStep = "script-tests"
    & (Join-Path $PSScriptRoot "test_build_scripts.ps1")
    Write-Host "NIKIO_STAGE DEV 2/6 Android APK"
    $ReportStage = "android"; $ReportStep = "android-build"
    & (Join-Path $PSScriptRoot "build_android_package.ps1") -BuildLease $Lease.Stream -EvidenceDir $EvidenceDir
    if ($LASTEXITCODE -ne 0) { $ReportCode = $LASTEXITCODE; throw "Build Android nieudany." }
    Write-Host "NIKIO_STAGE DEV 3/6 Srodowisko Windows"
    $ReportStage = "setup"; $ReportStep = "windows-setup"
    if (-not (Test-Path "windows\receiver\.venv\Scripts\python.exe")) {
        & (Join-Path $Repo "windows\receiver\setup_windows.ps1") -BuildLease $Lease.Stream
        if ($LASTEXITCODE -ne 0) { $ReportCode = $LASTEXITCODE; throw "Setup Windows nieudany." }
    }
    Write-Host "NIKIO_STAGE DEV 4/6 Testy regresyjne"
    $ReportStage = "deployment-tests"; $ReportStep = "deployment-suite"
    $ReportStep = "test_builder_android"
    & (Join-Path $Repo "windows\receiver\.venv\Scripts\python.exe") -m unittest discover -s (Join-Path $PSScriptRoot ".") -p test_builder_android.py
    if ($LASTEXITCODE -ne 0) { $ReportCode = $LASTEXITCODE; throw "Android deployment policy tests failed." }
    $ReportStep = "test_update_guard"
    & (Join-Path $Repo "windows\receiver\.venv\Scripts\python.exe") -m unittest discover -s $PSScriptRoot -p test_update_guard.py
    if ($LASTEXITCODE -ne 0) { $ReportCode = $LASTEXITCODE; throw "USB update guard tests failed." }
    $ReportStep = "test_obs_deploy"
    & (Join-Path $Repo "windows\receiver\.venv\Scripts\python.exe") -m unittest discover -s $PSScriptRoot -p test_obs_deploy.py
    if ($LASTEXITCODE -ne 0) { $ReportCode = $LASTEXITCODE; throw "OBS deployment tests failed." }
    $ReportStep = "test_obs_recovery"
    & (Join-Path $Repo "windows\receiver\.venv\Scripts\python.exe") -m unittest discover -s $PSScriptRoot -p test_obs_recovery.py
    if ($LASTEXITCODE -ne 0) { $ReportCode = $LASTEXITCODE; throw "OBS recovery tests failed." }
    $ReportStep = "test_release_signing"
    & (Join-Path $Repo "windows\receiver\.venv\Scripts\python.exe") -m unittest discover -s $PSScriptRoot -p test_release_signing.py
    if ($LASTEXITCODE -ne 0) { $ReportCode = $LASTEXITCODE; throw "Production APK verification tests failed." }
    $ReportStep = "test_installer_policy"
    & (Join-Path $Repo "windows\receiver\.venv\Scripts\python.exe") -m unittest discover -s $PSScriptRoot -p test_installer_policy.py
    if ($LASTEXITCODE -ne 0) { $ReportCode = $LASTEXITCODE; throw "Installer source policy tests failed." }
    $ReportStep = "test_obs_process_policy"
    & (Join-Path $Repo "windows\receiver\.venv\Scripts\python.exe") -m unittest discover -s $PSScriptRoot -p test_obs_process_policy.py
    if ($LASTEXITCODE -ne 0) { $ReportCode = $LASTEXITCODE; throw "OBS process inspection tests failed." }
    $ReportStep = "test_android_outcome"
    & (Join-Path $Repo "windows\receiver\.venv\Scripts\python.exe") -m unittest discover -s $PSScriptRoot -p test_android_outcome.py
    if ($LASTEXITCODE -ne 0) { $ReportCode = $LASTEXITCODE; throw "Android installation outcome tests failed." }
    $ReportStep = "test_diagnostic_policy"
    & (Join-Path $Repo "windows\receiver\.venv\Scripts\python.exe") -m unittest discover -s $PSScriptRoot -p test_diagnostic_policy.py
    if ($LASTEXITCODE -ne 0) { $ReportCode = $LASTEXITCODE; throw "Diagnostic policy tests failed." }
    $ReportStep = "test_component_diagnostic"
    & (Join-Path $Repo "windows\receiver\.venv\Scripts\python.exe") -m unittest discover -s $PSScriptRoot -p test_component_diagnostic.py
    if ($LASTEXITCODE -ne 0) { $ReportCode = $LASTEXITCODE; throw "Component diagnostic tests failed." }
    $ReportStep = "test_obs_install_transaction"
    & (Join-Path $Repo "windows\receiver\.venv\Scripts\python.exe") -m unittest discover -s $PSScriptRoot -p test_obs_install_transaction.py
    if ($LASTEXITCODE -ne 0) { $ReportCode = $LASTEXITCODE; throw "OBS install transaction tests failed." }
    $ReportStep = "test_obs_install_integration"
    & (Join-Path $Repo "windows\receiver\.venv\Scripts\python.exe") -m unittest discover -s $PSScriptRoot -p test_obs_install_integration.py
    if ($LASTEXITCODE -ne 0) { $ReportCode = $LASTEXITCODE; throw "OBS install integration tests failed." }
    $ReportStep = "test_host_transaction"
    & (Join-Path $Repo "windows\receiver\.venv\Scripts\python.exe") -m unittest discover -s $PSScriptRoot -p test_host_transaction.py
    if ($LASTEXITCODE -ne 0) { $ReportCode = $LASTEXITCODE; throw "Host transaction tests failed." }
    Write-Host "NIKIO_STAGE DEV 5/6 Odbiornik Windows"
    $ReportStage = "windows"; $ReportStep = "receiver-build"
    & (Join-Path $Repo "windows\receiver\build_exe.ps1") -BuildLease $Lease.Stream -EvidenceDir $EvidenceDir
    if ($LASTEXITCODE -ne 0) { $ReportCode = $LASTEXITCODE; throw "Build Windows nieudany." }
    Write-Host "NIKIO_STAGE DEV 6/6 Integralnosc i manifest"
    $ReportStage = "manifest"; $ReportStep = "artifact-check"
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
        $ReportStep = "integrity-record"
        & (Join-Path $Repo "windows\receiver\.venv\Scripts\python.exe") (Join-Path $PSScriptRoot "release_integrity.py") record $Repo $ReportSha $ReportVersion
        if ($LASTEXITCODE -ne 0) { $ReportCode = $LASTEXITCODE; throw "DEV integrity receipt failed; APK/EXE retained, RELEASE blocked." }
    }
    $ReportStep = "manifest-publish"
    $TempManifest = "$Manifest.tmp"
    $Result | ConvertTo-Json -Depth 4 | Set-Content -Encoding UTF8 $TempManifest
    [IO.File]::Move($TempManifest, $Manifest)
    if ($ReportSha) {
        $ReportStep = "dev-completion"
        & (Join-Path $Repo "windows\receiver\.venv\Scripts\python.exe") (Join-Path $PSScriptRoot "dev_completion.py") publish $Repo $ReportSha $ReportVersion (Split-Path -Leaf $Manifest)
        if ($LASTEXITCODE -ne 0) { $ReportCode = $LASTEXITCODE; throw "Mandatory DEV completion failed; deployment and RELEASE blocked." }
        Save-NikioReport $Repo "DEV" $ReportSha $ReportVersion $ReportStage "success" 0 $EvidenceDir $ReportStep $ReportClock.ElapsedMilliseconds
    }
    # Clear explicit recovery hold only under the common build lock after complete DEV.
    if ($ResumeHost -and (Test-Path -LiteralPath $RecoveryHold)) {
        if (-not $ReportSha) { throw "Recovery hold requires a clean successful DEV." }
        Remove-Item -LiteralPath $RecoveryHold -Force
    }
    Write-Host "OK: $Manifest" -ForegroundColor Green
} catch [System.OperationCanceledException] {
    Write-Host $_.Exception.Message -ForegroundColor Yellow
    exit 75
} catch {
    $Failure = $_
    # Local-only explanation remains visible in stdout and transcript; never upload exception text.
    Write-Host ("DEV ERROR [" + $ReportStage + "]: " + $Failure.Exception.Message) -ForegroundColor Red
    if ($ReportSha) { Save-NikioReport $Repo "DEV" $ReportSha $ReportVersion $ReportStage "failed" $ReportCode $EvidenceDir $ReportStep $ReportClock.ElapsedMilliseconds }
    elseif ($ReportStage -eq "preflight") {
        try {
            . (Join-Path $PSScriptRoot "builder_report.ps1")
            Save-NikioPreflightFailure $Repo $ReportStep $ReportClock.ElapsedMilliseconds $ExpectedHead
        } catch { Write-Warning "Diagnostyka preflight niedostepna." }
    }
    throw $Failure
} finally {
    if ($EvidenceDir) { Remove-Item -LiteralPath $EvidenceDir -Recurse -Force -ErrorAction SilentlyContinue }
    Pop-Location
    Stop-Transcript
}
} finally {
    Exit-NikioBuildLock $Lease
    try { . (Join-Path $PSScriptRoot "builder_report.ps1"); Start-NikioReportWorker $Repo } catch {}
}
