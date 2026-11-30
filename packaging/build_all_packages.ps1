param([switch]$Clean)

$ErrorActionPreference = "Stop"
$Repo = Split-Path -Parent $PSScriptRoot
. (Join-Path $PSScriptRoot "build_lock.ps1")
. (Join-Path $PSScriptRoot "builder_report.ps1")
try { $Lease = Enter-NikioBuildLock $Repo } catch [System.IO.IOException] { exit 75 }
$ReportSha = ""; $ReportVersion = ""; $ReportCode = 1
try {
    $Head = & git -C $Repo rev-parse HEAD
    if ($LASTEXITCODE -eq 0 -and $Head -cmatch '^[0-9a-f]{40}$') {
        $Dirty = & git -C $Repo status --porcelain --untracked-files=no
        if ($LASTEXITCODE -eq 0 -and -not $Dirty) {
            $match = [regex]::Match((Get-Content -Raw (Join-Path $Repo "app\build.gradle")), "versionName\s+\x27([^\x27]+)\x27")
            if ($match.Success) { $ReportSha = $Head; $ReportVersion = $match.Groups[1].Value }
        }
    }
    Write-Host "NikioCam - przygotowanie instalatora (czesciowy RELEASE)"
    $params = @{ BuildLease = $Lease.Stream }
    if ($Clean) { $params["RebuildHost"] = $true; $params["RebuildPlugin"] = $true }
    & (Join-Path $PSScriptRoot "build_installer.ps1") @params
    if ($LASTEXITCODE -ne 0) { $ReportCode = $LASTEXITCODE; throw "Build instalatora nieudany." }
    # Installer may reuse existing binaries; SHA identifies checkout, not verified ZIP.
    if ($ReportSha) { Save-NikioReport $Repo "RELEASE" $ReportSha $ReportVersion "installer" "incomplete" 0 }
    Write-Host "Podpisany APK i pelny pakiet dystrybucyjny nadal wymagaja osobnego przygotowania."
} catch [System.OperationCanceledException] {
    Write-Host "RELEASE odroczony."
    exit 75
} catch {
    if ($ReportSha) { Save-NikioReport $Repo "RELEASE" $ReportSha $ReportVersion "installer" "failed" $ReportCode }
    throw
} finally {
    Exit-NikioBuildLock $Lease
    Start-NikioReportWorker $Repo
}
