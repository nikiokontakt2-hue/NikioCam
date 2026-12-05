param([System.IO.FileStream]$BuildLease = $null, [string]$EvidenceDir = "")

$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "..\..\packaging\build_lock.ps1")
. (Join-Path $PSScriptRoot "..\..\packaging\builder_report.ps1")
$Lease = Enter-NikioBuildLock (Split-Path -Parent (Split-Path -Parent $PSScriptRoot)) $BuildLease
try {
Push-Location $PSScriptRoot
try {
Set-NikioDiagnosticStep $EvidenceDir "windows" "host-idle"
Assert-NikioHostIdle

Set-NikioDiagnosticStep $EvidenceDir "windows" "receiver-inputs"
$pythonExe = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $pythonExe)) {
    throw "Najpierw uruchom setup_windows.ps1."
}

$iconIco = Join-Path $PSScriptRoot "assets\CamDroid.ico"
$versionInfo = Join-Path $PSScriptRoot "version_info.txt"
$windowIcon16 = Join-Path $PSScriptRoot "assets\CamDroid-16.png"
$windowIcon32 = Join-Path $PSScriptRoot "assets\CamDroid-32.png"
$windowIcon48 = Join-Path $PSScriptRoot "assets\CamDroid-48.png"
$windowIcon64 = Join-Path $PSScriptRoot "assets\CamDroid-64.png"

if (-not (Test-Path $iconIco)) { throw "Nie znaleziono ikony Windows: $iconIco" }
foreach ($runtimeIcon in @($windowIcon16, $windowIcon32, $windowIcon48, $windowIcon64)) {
    if (-not (Test-Path $runtimeIcon)) { throw "Nie znaleziono ikony aplikacji: $runtimeIcon" }
}
if (-not (Test-Path $versionInfo)) { throw "Nie znaleziono metadanych wersji: $versionInfo" }

# Never remove the current EXE before the replacement has passed its smoke test.
$Dist = Join-Path $PSScriptRoot "dist"
New-Item -ItemType Directory -Force -Path $Dist | Out-Null
$Transaction = Join-Path $PSScriptRoot "..\..\packaging\host_transaction.py"
Set-NikioDiagnosticStep $EvidenceDir "windows" "host-idle"
& $pythonExe $Transaction idle $Dist
if ($LASTEXITCODE -eq 75) { throw [System.OperationCanceledException]::new("Receiver or OBS is running.") }
if ($LASTEXITCODE -ne 0) { throw "Windows process inventory unavailable; not treating as a busy process." }
Set-NikioDiagnosticStep $EvidenceDir "windows" "host-recovery"
& $pythonExe $Transaction recover $Dist
if ($LASTEXITCODE -eq 75) { throw [System.OperationCanceledException]::new("Receiver recovery deferred.") }
if ($LASTEXITCODE -ne 0) { throw "Receiver recovery failed; copies retained." }
$Stage = Join-Path $PSScriptRoot "build\nikio-stage"
$Work = Join-Path $PSScriptRoot "build\nikio-pyinstaller"
$Spec = Join-Path $PSScriptRoot "build\nikio-spec"
$Candidate = Join-Path $Stage "NikioCam"
$CandidateExe = Join-Path $Candidate "NikioCam.exe"
$Root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$BuildVersion = [regex]::Match((Get-Content -Raw -LiteralPath (Join-Path $PSScriptRoot "receiver.py")), 'APP_VERSION = "([0-9.]+)"')
if (-not $BuildVersion.Success) { throw "Receiver version unavailable." }
$Version = $BuildVersion.Groups[1].Value + "-nikio"
$ResumeTool = Join-Path $Root "packaging\dev_resume.py"
$ResumeSha = & git -C $Root rev-parse HEAD
if ($LASTEXITCODE -ne 0) { $ResumeSha = "" }
$Reuse = ""
if ($EvidenceDir -and $ResumeSha -cmatch '^[a-f0-9]{40}$') {
    $Reuse = & $pythonExe $ResumeTool host-check $Root $ResumeSha $Version $EvidenceDir
    if ($LASTEXITCODE -ne 0) { $Reuse = "" }
}
if ($Reuse -eq "installed") {
    Write-Host "DEV: previously smoke-tested receiver already published; verified fingerprint."
    return
}
if ($Reuse -ne "stage") {
if ($EvidenceDir) { Remove-Item -LiteralPath (Join-Path $EvidenceDir "host-candidate.json") -Force -ErrorAction SilentlyContinue }
foreach ($Directory in @($Stage, $Work, $Spec)) {
    Remove-Item -Recurse -Force -ErrorAction SilentlyContinue $Directory
    New-Item -ItemType Directory -Force -Path $Directory | Out-Null
}
New-Item -ItemType Directory -Force -Path $Dist | Out-Null

Set-NikioDiagnosticStep $EvidenceDir "windows" "pip-dependencies"
& $pythonExe -m pip install -r requirements.txt
if ($LASTEXITCODE -ne 0) { throw "Nie udalo sie zainstalowac zaleznosci." }
Set-NikioDiagnosticStep $EvidenceDir "windows" "python-compile"
& $pythonExe -m compileall -q receiver.py receiver_core.py preview_slot.py receiver_cleanup.py latency_policy.py video_bridge.py bridge_lifecycle.py latest_mailbox.py media_buffers.py audio_bridge.py audio_epoch.py audio_monitor.py av_timing.py virtual_camera.py virtual_canvas.py virtual_policy.py ui_policy.py camera_controls.py auto_tune.py session_health.py session_audit.py runtime_resources.py runtime_evidence.py diagnostic_charts.py verified_profile.py phone_clock.py tripod_policy.py standby_policy.py control_policy.py draft_merge.py local_apk.py quality_policy.py i18n.py i18n_extra_europe.py i18n_extra_world.py i18n_runtime_legacy.py messages_pl.py usb_transport.py usb_setup.py usb_priority.py windows_startup.py hardware_decode.py decoder_policy.py runtime_policy.py render_policy.py preview_policy.py preview_work.py stream_health.py instance_guard.py tests
if ($LASTEXITCODE -ne 0) { throw "Kod Python zawiera blad skladni." }
$EvidenceRunner = Join-Path $PSScriptRoot "..\..\packaging\builder_test_evidence.py"
Set-NikioDiagnosticStep $EvidenceDir "windows" "reporter-tests"
if ($EvidenceDir) {
    & $pythonExe $EvidenceRunner reporter $EvidenceDir
} else {
    & $pythonExe -m unittest discover -s "..\..\packaging" -p "test_*.py" -v
}
if ($LASTEXITCODE -ne 0) { throw "Testy raportowania buildera nie przeszly." }
Set-NikioDiagnosticStep $EvidenceDir "windows" "receiver-tests"
if ($EvidenceDir) {
    & $pythonExe $EvidenceRunner receiver $EvidenceDir
} else {
    & $pythonExe -m unittest discover -s tests -v
}
if ($LASTEXITCODE -ne 0) { throw "Testy odbiornika nie przeszly." }
Set-NikioDiagnosticStep $EvidenceDir "windows" "pyinstaller-install"
& $pythonExe -m pip install --upgrade pyinstaller
if ($LASTEXITCODE -ne 0) { throw "Nie udalo sie zainstalowac PyInstaller." }

# Record the build identity, never substitute the later checkout SHA.
$BuildIdentity = Join-Path $Work "nikio-build-identity.json"
$Identity = @{version=$BuildVersion.Groups[1].Value}
$BuiltHead = & git -C $Root rev-parse HEAD
if ($LASTEXITCODE -eq 0 -and $BuiltHead -cmatch '^[0-9a-f]{40}$') {
    $Dirty = & git -C $Root status --porcelain --untracked-files=no
    if ($LASTEXITCODE -eq 0 -and -not $Dirty) { $Identity.sha = $BuiltHead }
}
$Identity | ConvertTo-Json -Compress | Set-Content -Encoding UTF8 -LiteralPath $BuildIdentity
$pyInstallerArgs = @(
    "-m", "PyInstaller",
    "--noconfirm",
    "--clean",
    "--windowed",
    "--onedir",
    "--name", "NikioCam",
    "--distpath", $Stage,
    "--workpath", $Work,
    "--specpath", $Spec,
    "--icon", $iconIco,
    "--version-file", $versionInfo,
    "--add-data", "$BuildIdentity;assets",
    "--add-data", "$windowIcon16;assets",
    "--add-data", "$windowIcon32;assets",
    "--add-data", "$windowIcon48;assets",
    "--add-data", "$windowIcon64;assets",
    "--collect-all", "av",
    "--collect-all", "pyglet",
    "--collect-all", "pyvirtualcam",
    "receiver.py"
)

Set-NikioDiagnosticStep $EvidenceDir "windows" "pyinstaller-build"
& $pythonExe @pyInstallerArgs
if ($LASTEXITCODE -ne 0) {
    throw "Nie udalo sie zbudowac NikioCam (kod $LASTEXITCODE)."
}

# Test the actual packaged process before replacing the previous working EXE.
if (-not (Test-Path $CandidateExe)) { throw "Brak zbudowanego EXE." }
$SmokeLog = Join-Path $Work "smoke-test-error.log"
Set-NikioDiagnosticStep $EvidenceDir "windows" "exe-smoke"
$Probe = Start-Process -FilePath $CandidateExe -ArgumentList @("--self-test", "--self-test-log", ('"' + $SmokeLog + '"')) -PassThru
if (-not $Probe.WaitForExit(90000)) {
    Stop-Process -Id $Probe.Id -Force -ErrorAction SilentlyContinue
    throw "Test EXE przekroczyl limit czasu. Poprzedni EXE pozostaje."
}
if ($Probe.ExitCode -ne 0) {
    $Reason = switch ($Probe.ExitCode) {
        2 { "Brak zaleznosci" }
        3 { "Konwersja obrazu" }
        4 { "Brak API Pyglet" }
        5 { "Blad importu lub konwersji" }
        6 { "Brak formatu I420 kamery" }
        7 { "Blad interfejsu graficznego" }
        default { "Nieznany blad" }
    }
    if (Test-Path $SmokeLog) { Get-Content $SmokeLog | Write-Host }
    throw "Test EXE nieudany: $Reason (kod $($Probe.ExitCode)). Poprzedni EXE pozostaje."
}

if ($EvidenceDir -and $ResumeSha -cmatch '^[a-f0-9]{40}$') {
    & $pythonExe $ResumeTool host-record $Root $ResumeSha $Version $EvidenceDir
    if ($LASTEXITCODE -ne 0) { Write-Warning "Receiver checkpoint unavailable; next cycle may rebuild receiver." }
}
} else {
    Write-Host "DEV: reusing verified smoke-tested receiver candidate; no PyInstaller rebuild."
}
Set-NikioDiagnosticStep $EvidenceDir "windows" "exe-publish"
Assert-NikioHostIdle
& $pythonExe $Transaction publish $Dist $Candidate
if ($LASTEXITCODE -eq 75) { throw [System.OperationCanceledException]::new("Receiver publication deferred.") }
if ($LASTEXITCODE -ne 0) { throw "Receiver publication failed; recoverable copies retained." }
Write-Host ""
Write-Host "OK: dist\NikioCam\NikioCam.exe" -ForegroundColor Green
Write-Host "Poprzednia wersja (jesli istniala): dist\NikioCam.previous"

if (Test-Path (Join-Path $Dist "CamDroid\CamDroid.exe")) {
    Write-Host "Stara wersja CamDroid pozostala jako kopia. Uruchamiaj dist\NikioCam\NikioCam.exe i zaktualizuj skrot." -ForegroundColor Yellow
}

} finally { Pop-Location }
} finally {
    Exit-NikioBuildLock $Lease
}
