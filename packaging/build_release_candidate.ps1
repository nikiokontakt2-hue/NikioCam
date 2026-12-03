# Explicit local RELEASE candidate. Never rebuild or overwrite working DEV.
$ErrorActionPreference = "Stop"
$Repo = Split-Path -Parent $PSScriptRoot
. (Join-Path $PSScriptRoot "build_lock.ps1")
. (Join-Path $PSScriptRoot "builder_report.ps1")
try { $Lease = Enter-NikioBuildLock $Repo } catch [System.IO.IOException] { exit 75 }
$Stage = ""; $Sha = ""; $Version = ""; $ReportStage = "preflight"; $Code = 1
$ReportStep = "release-inputs"; $ReportClock = [Diagnostics.Stopwatch]::StartNew()
try {
    Assert-NikioReceiverIdle
    $Head = & git -C $Repo rev-parse HEAD
    if ($LASTEXITCODE -ne 0 -or $Head -cnotmatch '^[0-9a-f]{40}$') { throw "Nie mozna odczytac HEAD." }
    $Dirty = & git -C $Repo status --porcelain --untracked-files=no
    if ($LASTEXITCODE -ne 0 -or $Dirty) { throw "RELEASE wymaga czystego checkout." }
    $match = [regex]::Match((Get-Content -Raw (Join-Path $Repo "app\build.gradle")), "versionName\s+\x27([^\x27]+)\x27")
    if (-not $match.Success) { throw "Brak wersji." }
    $Sha = $Head; $Version = $match.Groups[1].Value
    $Python = Join-Path $Repo "windows\receiver\.venv\Scripts\python.exe"
    $Tool = Join-Path $PSScriptRoot "release_integrity.py"
    if (-not (Test-Path -LiteralPath $Python)) { throw "Najpierw wykonaj DEV." }
    $candidate = Join-Path (Join-Path $Repo "release") ("candidate-stage-" + [Guid]::NewGuid().ToString("N"))
    New-Item -ItemType Directory -Path $candidate | Out-Null
    $Stage = $candidate
    $ReportStep = "dev-snapshot"
    & $Python $Tool stage $Repo $Sha $Version $Stage
    if ($LASTEXITCODE -ne 0) { $Code = $LASTEXITCODE; throw "Wymagany aktualny DEV i zgodne pliki." }
    $ReportStage = "installer"; $ReportStep = "obs-build"
    & (Join-Path $Repo "obs-plugin\build_windows.ps1") -BuildLease $Lease.Stream -OutputDirectory $Stage
    if ($LASTEXITCODE -ne 0) { $Code = $LASTEXITCODE; throw "Build OBS nieudany." }
    $ReportStep = "installer-build"
    & (Join-Path $PSScriptRoot "build_installer.ps1") -BuildLease $Lease.Stream -CandidateRoot $Stage
    if ($LASTEXITCODE -ne 0) { $Code = $LASTEXITCODE; throw "Instalator kandydata nieudany." }
    $ReportStage = "distribution"; $ReportStep = "candidate-package"
    $Now = & git -C $Repo rev-parse HEAD
    if ($LASTEXITCODE -ne 0 -or $Now -cne $Sha) { throw "HEAD zmienil sie." }
    $Dirty = & git -C $Repo status --porcelain --untracked-files=no
    if ($LASTEXITCODE -ne 0 -or $Dirty) { throw "Zrodla zmienily sie." }
    & $Python $Tool package $Repo $Sha $Version $Stage
    if ($LASTEXITCODE -ne 0) { $Code = $LASTEXITCODE; throw "Pakiet kandydata nieudany." }
    Save-NikioReport $Repo "RELEASE" $Sha $Version $ReportStage "incomplete" 0 "" $ReportStep $ReportClock.ElapsedMilliseconds
    Write-Host "Kandydat ZIP gotowy lokalnie. APK debug, podpis Windows niezweryfikowany. NIE jest to finalny RELEASE."
} catch [System.OperationCanceledException] {
    Write-Host "RELEASE odroczony."
    exit 75
} catch {
    if ($Sha) { Save-NikioReport $Repo "RELEASE" $Sha $Version $ReportStage "failed" $Code "" $ReportStep $ReportClock.ElapsedMilliseconds }
    throw
} finally {
    if ($Stage) { Remove-Item -LiteralPath $Stage -Recurse -Force -ErrorAction SilentlyContinue }
    Exit-NikioBuildLock $Lease
    Start-NikioReportWorker $Repo
}
