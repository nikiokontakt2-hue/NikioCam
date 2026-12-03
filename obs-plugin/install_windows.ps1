# Compatibility entry point: use the guarded builder rather than destructive copies.
$ErrorActionPreference = "Stop"
$Repo = Split-Path -Parent $PSScriptRoot
Write-Host "NikioCam: use the current verified DEV and transactional OBS installer."
& powershell -NoProfile -NonInteractive -ExecutionPolicy Bypass -File (Join-Path $Repo "packaging\deploy_component.ps1") -Component obs
exit $LASTEXITCODE
