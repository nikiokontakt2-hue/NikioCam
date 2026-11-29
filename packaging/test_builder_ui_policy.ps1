# Run without network, Windows Forms, or build artifacts.
$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "builder_ui_policy.ps1")
$script:Cases = 0
function Assert-Equal($Actual, $Expected) {
    if ($Actual -cne $Expected) { throw "Expected [$Expected], got [$Actual]" }
    $script:Cases++
}
Assert-Equal (Get-NikioCountdown 0 30) 30
Assert-Equal (Get-NikioCountdown 1.2 30) 29
Assert-Equal (Get-NikioCountdown 29.9 30) 1
Assert-Equal (Get-NikioCountdown 40 30) 0
Assert-Equal (Get-NikioCycleStatus 0) "OK"
Assert-Equal (Get-NikioCycleStatus 75) "DEFERRED"
Assert-Equal (Get-NikioCycleStatus 1) "ERROR"
Assert-Equal (Get-NikioBuildStatus $null $false) "NONE"
Assert-Equal (Get-NikioBuildStatus @{status="success"} $true) "SUCCESS"
Assert-Equal (Get-NikioBuildStatus @{status="success"} $false) "MISSING"
Assert-Equal (Get-NikioBuildStatus @{status="failed"} $true) "FAILED"
Assert-Equal (Get-NikioBuildStatus @{status="attempting"} $true) "ATTEMPTED"
Assert-Equal (Get-NikioBuildStatus @{status="deferred"} $true) "DEFERRED"
Assert-Equal (Get-NikioBuildStatus @{status="bad"} $true) "UNKNOWN"
Assert-Equal (Limit-NikioLog "abcdef" 3) "def"
Assert-Equal (Limit-NikioLog "abc" 10) "abc"
Write-Host "PASS: $Cases builder UI policy assertions."
