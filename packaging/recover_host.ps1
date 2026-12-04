# Explicit local receiver recovery/rollback, without touching user settings.
$ErrorActionPreference = "Stop"
$Repo = Split-Path -Parent $PSScriptRoot
. (Join-Path $PSScriptRoot "build_lock.ps1")
. (Join-Path $PSScriptRoot "builder_report.ps1")
try { $Lease = Enter-NikioBuildLock $Repo } catch [System.IO.IOException] { exit 75 }
$Code = 1; $Sha = ""; $Version = ""; $Step = "host-recovery"
$Clock = [Diagnostics.Stopwatch]::StartNew()
try {
    Assert-NikioReceiverIdle
    if (Get-Process -Name obs64,obs32,obs -ErrorAction SilentlyContinue) { exit 75 }
    $Release = Join-Path $Repo "release"
    $Dist = Join-Path $Repo "windows\receiver\dist"
    $Python = Join-Path $Repo "windows\receiver\.venv\Scripts\python.exe"
    if (-not (Test-Path -LiteralPath $Python -PathType Leaf)) { throw "Local Python missing." }
    $Head = & git -C $Repo rev-parse HEAD
    if ($LASTEXITCODE -eq 0 -and $Head -cmatch '^[0-9a-f]{40}$') { $Sha = $Head }
    $match = [regex]::Match((Get-Content -Raw -LiteralPath (Join-Path $Repo "app\build.gradle")), "versionName\s+\x27([^\x27]+)\x27")
    if ($match.Success) { $Version = $match.Groups[1].Value }
    if (-not (Test-Path -LiteralPath $Dist -PathType Container)) { throw "Receiver directory missing." }
    $Action = "recover"
    if (-not (Test-Path -LiteralPath (Join-Path $Dist "NikioCam.transaction.json")) -and
        -not (Test-Path -LiteralPath (Join-Path $Dist "NikioCam.pending")) -and
        (Test-Path -LiteralPath (Join-Path $Dist "NikioCam")) -and
        (Test-Path -LiteralPath (Join-Path $Dist "NikioCam.previous"))) {
        $Action = "rollback"; $Step = "host-rollback"
    }
    # Before any mutation, invalidate the old DEV proof without deleting it.
    # This prevents automatic component updates and packaging of a restored host.
    $Hold = Join-Path $Release "host-recovery.hold"
    "Explicit recovery; use manual Retry to resume builds." | Set-Content -Encoding ASCII -LiteralPath $Hold
    foreach ($Name in @("dev-integrity.json","last-success-DEV.json")) {
        $Path = Join-Path $Release $Name
        if (Test-Path -LiteralPath $Path) {
            $Archive = Join-Path $Release ($Name + ".before-recovery-" + [Guid]::NewGuid().ToString("N"))
            [IO.File]::Move($Path,$Archive)
        }
    }
    & $Python (Join-Path $PSScriptRoot "host_transaction.py") $Action $Dist
    $Code = $LASTEXITCODE
    if ($Code -ne 0 -and $Code -ne 75) { throw "Receiver recovery failed; copies retained." }
    if ($Sha) { Save-NikioReport $Repo "DEV" $Sha $Version "windows" "incomplete" $Code "" $Step $Clock.ElapsedMilliseconds }
    Write-Host "Automatic builds paused by recovery. Use manual Retry when ready."
    exit $Code
} catch [System.OperationCanceledException] {
    exit 75
} catch {
    if ($Sha) { Save-NikioReport $Repo "DEV" $Sha $Version "windows" "failed" $Code "" $Step $Clock.ElapsedMilliseconds }
    throw
} finally {
    Exit-NikioBuildLock $Lease
    Start-NikioReportWorker $Repo
}
