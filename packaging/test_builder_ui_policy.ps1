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
Assert-Equal (Get-NikioLogGroup "AUDIT") "RELEASE"
Assert-Equal (Get-NikioLogGroup "ANDROID") "COMPONENTS"
Assert-Equal (Get-NikioLogGroup "AUTO") "AUTO"
$sha = "a"*40
$dev = @{status="success";sha=$sha}
$auto = @{status="candidate";sha=$sha}
Assert-Equal (Get-NikioAutoEligibility $dev $null $true $false $sha) $true
Assert-Equal (Get-NikioAutoEligibility $dev $null $false $false $sha) $false
Assert-Equal (Get-NikioAutoEligibility $dev $auto $true $false $sha) $false
Assert-Equal (Get-NikioAutoEligibility $dev $auto $true $true $sha) $true
Assert-Equal (Get-NikioAutoEligibility $dev @{status="failed";sha=$sha} $true $false $sha) $false
Assert-Equal (Get-NikioAutoEligibility $dev @{status="attempting";sha=$sha} $true $false $sha) $false
Assert-Equal (Get-NikioAutoEligibility $dev @{status="deferred";sha=$sha} $true $false $sha) $true
Assert-Equal (Get-NikioAutoEligibility $dev @{status="failed";sha=("b"*40)} $true $false $sha) $true
Assert-Equal (Get-NikioAutoEligibility @{status="failed";sha=$sha} $null $true $true $sha) $false
Assert-Equal (Get-NikioAutoEligibility $dev $null $true $true ("b"*40)) $false
Assert-Equal (Get-NikioSuccessAge "2026-12-04T10:00:00Z" ([datetimeoffset]"2026-12-04T11:02:03Z")) "1 h 2 min 3 s temu"
Assert-Equal (Get-NikioSuccessAge "" ([datetimeoffset]::Now)) "brak danych"
Assert-Equal (Get-NikioSuccessAge "2026-12-05T00:00:00Z" ([datetimeoffset]"2026-12-04T11:02:03Z")) "sprawdz zegar"
$stage=Get-NikioStage "NIKIO_STAGE DEV 1/6 Preflight" "DEV"
Assert-Equal $stage.number 1
Assert-Equal $stage.total 6
$stage=Get-NikioStage ("NIKIO_STAGE RELEASE 1/5 Input"+[Environment]::NewLine+"NIKIO_STAGE RELEASE 4/5 Installer") "AUTO"
Assert-Equal $stage.number 4
Assert-Equal $stage.name "Installer"
Assert-Equal ($null -eq (Get-NikioStage "NIKIO_STAGE DEV 6/5 Bad" "DEV")) $true
Assert-Equal ($null -eq (Get-NikioStage "NIKIO_STAGE RELEASE 1/5 Input" "DEV")) $true
$failure = @{sha=$sha; result="failed"; stage="android"; diagnostic=@{step="sdk"}; code=1}
Assert-Equal (Get-NikioDevFailure $failure $sha) "Blad DEV: android / sdk (kod 1)"
Assert-Equal (Get-NikioDevFailure $failure ("b"*40)) ""
$failure.diagnostic.step = "private/path"
Assert-Equal (Get-NikioDevFailure $failure $sha) ""
$receipt = @{sha=$sha;version="0.7.19-nikio";mode="DEV";stage="manifest";result="success";code=0}
$manifest = @{git_head=$sha;version="0.7.19-nikio";tracked_changes=$false}
Assert-Equal (Get-NikioCompletedDev $receipt $manifest) $true
$manifest.tracked_changes=$true
Assert-Equal (Get-NikioCompletedDev $receipt $manifest) $false
$manifest.tracked_changes=$false
Assert-Equal (Get-NikioCameraEligibility $receipt $manifest $null $sha $true $false) $true
Assert-Equal (Get-NikioCameraEligibility $receipt $manifest $null $sha $false $false) $false
Assert-Equal (Get-NikioCameraEligibility $receipt $manifest $null ("b"*40) $true $false) $false
Assert-Equal (Get-NikioCameraEligibility $receipt $manifest @{status="failed";sha=$sha} $sha $true $false) $false
Assert-Equal (Get-NikioCameraEligibility $receipt $manifest @{status="attempting";sha=$sha} $sha $true $false) $false
Assert-Equal (Get-NikioCameraEligibility $receipt $manifest @{status="deferred";sha=$sha} $sha $true $false) $true
Assert-Equal (Get-NikioCameraEligibility $receipt $manifest @{status="ready";sha=$sha} $sha $true $true) $false
Assert-Equal (Get-NikioCameraEligibility $receipt $manifest @{status="ready";sha=$sha} $sha $true $false) $true
Assert-Equal (Get-NikioCameraEligibility $receipt $manifest @{status="failed";sha=("b"*40)} $sha $true $false) $true
Write-Host "PASS: $Cases builder UI policy assertions."
