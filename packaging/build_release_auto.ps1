# Explicitly opted-in automatic signed candidate, never install or publish.
param([Parameter(Mandatory=$true)][ValidatePattern('^[0-9a-f]{40}$')][string]$ExpectedHead,[switch]$Retry)
$ErrorActionPreference = "Stop"
$Repo = Split-Path -Parent $PSScriptRoot
$Release = Join-Path $Repo "release"
$Consent = Join-Path $Release "release-auto.enabled"
$StatePath = Join-Path $Release "release-auto.json"
. (Join-Path $PSScriptRoot "atomic_file.ps1")
if (-not (Test-Path -LiteralPath $Consent)) { exit 75 }
try { $Lease = [IO.File]::Open((Join-Path $Release "release-auto.lock"),"OpenOrCreate","ReadWrite","None") }
catch [IO.IOException] { exit 75 }
function Save-AutoState([string]$Status,[int]$Code) {
    $Temp = "$StatePath.tmp"
    @{sha=$ExpectedHead; status=$Status; code=$Code; utc=[DateTime]::UtcNow.ToString("o")} |
        ConvertTo-Json -Compress | Set-Content -Encoding UTF8 -LiteralPath $Temp
    Publish-NikioAtomicFile $Temp $StatePath
}
$Attempted = $false
try {
    if (-not (Test-Path -LiteralPath $Consent) -or (Test-Path -LiteralPath (Join-Path $Release "host-recovery.hold"))) { exit 75 }
    if (Get-Process -Name NikioCam,CamDroid -ErrorAction SilentlyContinue) { exit 75 }
    $Head = & git -C $Repo rev-parse HEAD
    if ($LASTEXITCODE -ne 0 -or $Head -cne $ExpectedHead) { exit 75 }
    $Dev = Get-Content -Raw -LiteralPath (Join-Path $Release "builder-state.json") | ConvertFrom-Json
    if ($Dev.status -ne "success" -or $Dev.sha -cne $ExpectedHead) { exit 75 }
    if (Test-Path -LiteralPath $StatePath) {
        try { $Previous = Get-Content -Raw -LiteralPath $StatePath | ConvertFrom-Json }
        catch { if (-not $Retry) { throw "Invalid AUTO state; explicit Retry required." }; $Previous = $null }
        if (-not $Retry -and $Previous.sha -ceq $ExpectedHead -and $Previous.status -in @("attempting","failed","candidate")) { exit 0 }
    }
    $Production = Join-Path $Release "production"
    $Filter = "distribution-" + $ExpectedHead.Substring(0,12) + "-*"
    $Before = @(Get-ChildItem -LiteralPath $Production -Directory -Filter $Filter -ErrorAction SilentlyContinue | ForEach-Object FullName)
    Save-AutoState "attempting" -1
    $Attempted = $true
    $env:NIKIO_RELEASE_ORIGIN = "AUTO"
    & powershell -NoProfile -NonInteractive -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot "build_signed_release.ps1") -ExpectedHead $ExpectedHead
    $Code = $LASTEXITCODE
    if ($Code -eq 75) { Save-AutoState "deferred" 75; exit 75 }
    if ($Code -ne 0) { Save-AutoState "failed" $Code; exit $Code }
    $New = @(Get-ChildItem -LiteralPath $Production -Directory -Filter $Filter -ErrorAction Stop | Where-Object { $_.FullName -notin $Before })
    if ($New.Count -ne 1) { throw "New signed candidate directory missing or ambiguous." }
    $Zip = Join-Path $New[0].FullName "NikioCam-SIGNED-CANDIDATE.zip"
    $Checksum = Join-Path $New[0].FullName "SHA256.txt"
    $Hash = (Get-FileHash -LiteralPath $Zip -Algorithm SHA256).Hash.ToLowerInvariant()
    if ((Get-Content -Raw -LiteralPath $Checksum).Trim() -cne ($Hash + "  NikioCam-SIGNED-CANDIDATE.zip")) { throw "New signed candidate checksum mismatch." }
    $Now = & git -C $Repo rev-parse HEAD
    if ($LASTEXITCODE -ne 0 -or $Now -cne $ExpectedHead) { throw "Source changed after automatic candidate." }
    Save-AutoState "candidate" 0
    Write-Host "Automatic signed candidate assembled. Installation and device tests pending."
    exit 0
} catch {
    if ($Attempted) { Save-AutoState "failed" 1 }
    Write-Host "Automatic RELEASE failed: $($_.Exception.Message)"
    exit 1
} finally { $Lease.Dispose() }
