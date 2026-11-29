# Syntax and lock preflight: no dependency installation, build or network.
$ErrorActionPreference = "Stop"
$Repo = Split-Path -Parent $PSScriptRoot
$Scripts = @(
    Get-ChildItem -LiteralPath $PSScriptRoot -Filter "*.ps1" -File
    Get-ChildItem -LiteralPath (Join-Path $Repo "windows\receiver") -Filter "*.ps1" -File
    Get-ChildItem -LiteralPath (Join-Path $Repo "obs-plugin") -Filter "*.ps1" -File
)
$Failed = @()
foreach ($Script in $Scripts) {
    $Tokens = $null
    $Errors = $null
    [void][System.Management.Automation.Language.Parser]::ParseFile(
        $Script.FullName, [ref]$Tokens, [ref]$Errors)
    foreach ($Problem in $Errors) {
        $Failed += "$($Script.Name):$($Problem.Extent.StartLineNumber): $($Problem.Message)"
    }
}
if ($Failed.Count) {
    $Failed | ForEach-Object { Write-Host $_ -ForegroundColor Red }
    throw "PowerShell syntax preflight failed."
}
Write-Host "PASS: parsed $($Scripts.Count) PowerShell scripts."
& (Join-Path $PSScriptRoot "test_build_lock.ps1")

& (Join-Path $PSScriptRoot "test_builder_ui_policy.ps1")

& (Join-Path $PSScriptRoot "test_builder_remote.ps1")
