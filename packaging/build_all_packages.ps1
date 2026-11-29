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
& $installer @params
if ($LASTEXITCODE -ne 0) {
    throw "Build do instalador Windows falhou."
}

Write-Host ""
Write-Host "Android: o APK publico assinado e gerado separadamente no Android Studio." -ForegroundColor Yellow
Write-Host "A chave de assinatura permanece fora do repositorio e nao e automatizada por este script." -ForegroundColor Yellow
