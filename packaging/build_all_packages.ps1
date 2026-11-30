param(
    [switch]$Clean
)

$ErrorActionPreference = "Stop"

Write-Host "NikioCam release packaging" -ForegroundColor Cyan
Write-Host ""
Write-Host "Windows: gerando o instalador oficial..." -ForegroundColor Cyan

$installer = Join-Path $PSScriptRoot "build_installer.ps1"
$params = @{}
if ($Clean) {
    $params["RebuildHost"] = $true
    $params["RebuildPlugin"] = $true
}
$Repo = Split-Path -Parent $PSScriptRoot
. (Join-Path $PSScriptRoot "builder_report.ps1")
$ReportSha = ""; $ReportVersion = ""
$Head = & git -C $Repo rev-parse HEAD
if ($LASTEXITCODE -eq 0 -and $Head -cmatch '^[0-9a-f]{40}

Write-Host ""
Write-Host "Android: o APK publico assinado e gerado separadamente no Android Studio." -ForegroundColor Yellow
Write-Host "A chave de assinatura permanece fora do repositorio e nao e automatizada por este script." -ForegroundColor Yellow
) {
    $Dirty = & git -C $Repo status --porcelain --untracked-files=no
    if ($LASTEXITCODE -eq 0 -and -not $Dirty) {
        $match = [regex]::Match((Get-Content -Raw (Join-Path $Repo "app\build.gradle")), "versionName\s+\x27([^\x27]+)\x27")
        if ($match.Success) { $ReportSha = $Head; $ReportVersion = $match.Groups[1].Value }
    }
}
try {
    & $installer @params
    if ($LASTEXITCODE -ne 0) { throw "Build do instalador Windows falhou." }
    # Existing installer is only part of RELEASE, not a signed distribution ZIP.
    if ($ReportSha) { Save-NikioReport $Repo "RELEASE" $ReportSha $ReportVersion "installer" "incomplete" 0 }
} catch {
    if ($ReportSha) { Save-NikioReport $Repo "RELEASE" $ReportSha $ReportVersion "installer" "failed" 1 }
    throw
} finally { Start-NikioReportWorker $Repo }

Write-Host ""
Write-Host "Android: o APK publico assinado e gerado separadamente no Android Studio." -ForegroundColor Yellow
Write-Host "A chave de assinatura permanece fora do repositorio e nao e automatizada por este script." -ForegroundColor Yellow
