param(
    [Parameter(Mandatory=$true)][ValidateSet("android","obs")][string]$Component,
    [switch]$Automatic,
    [switch]$Recover,
    [switch]$MigrateLegacy,
    [string]$SignedArchive = ""
)
if ($Component -eq "obs" -and $Automatic) { Write-Host "Legacy OBS plugin AUTO retired; system camera is independent."; exit 0 }
if ($SignedArchive -and ($Component -ne "obs" -or $Automatic -or $Recover -or $MigrateLegacy)) { throw "Signed OBS requires explicit manual deployment." }
if ($MigrateLegacy -and ($Component -ne "obs" -or $Automatic -or $Recover)) { throw "Migration requires explicit manual OBS update." }
$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "atomic_file.ps1")
$Repo = Split-Path -Parent $PSScriptRoot
$Release = Join-Path $Repo "release"
New-Item -ItemType Directory -Force -Path $Release | Out-Null
try {
    $StatusLease = [IO.File]::Open((Join-Path $Release ("deploy-" + $Component + ".lock")), "OpenOrCreate", "ReadWrite", "None")
} catch [System.IO.IOException] { exit 75 }
try {
$Head = & git -C $Repo rev-parse HEAD
if ($LASTEXITCODE -ne 0 -or $Head -notmatch '^[0-9a-f]{40}$') { exit 1 }
$StatePath = Join-Path $Release ("deploy-" + $Component + ".json")
$Version = ""
try {
    $match = [regex]::Match((Get-Content -Raw -LiteralPath (Join-Path $Repo "app\build.gradle")), "versionName\s+\x27([^\x27]+)\x27")
    if ($match.Success) { $Version = $match.Groups[1].Value }
} catch {}
 $Operation = if ($SignedArchive) { "signed-release" } elseif ($Recover) { "recovery" } elseif ($Automatic) { "automatic" } else { "manual" }
$Clock = [Diagnostics.Stopwatch]::StartNew()
function Save-ComponentState([string]$Status,[int]$Code) {
    $Temp = "$StatePath.tmp"
    @{sha=$Head; version=$Version; operation=$Operation; status=$Status; code=$Code;
        elapsed_ms=$Clock.ElapsedMilliseconds; utc=[DateTime]::UtcNow.ToString("yyyy-MM-ddTHH:mm:ssZ")} |
        ConvertTo-Json | Set-Content -Encoding UTF8 -LiteralPath $Temp
    Publish-NikioAtomicFile $Temp $StatePath
}
if ($Automatic) {
    if (-not (Test-Path -LiteralPath (Join-Path $Release ($Component + "-auto.enabled")))) { exit 0 }
    if ($Component -eq "android" -and -not (Test-Path -LiteralPath (Join-Path $Release "android-pair.json"))) { exit 75 }
    if (Test-Path -LiteralPath $StatePath) {
        $Last = Get-Content -Raw -LiteralPath $StatePath | ConvertFrom-Json
        if ($Last.sha -eq $Head -and $Last.status -in @("success","failed","attempting","recovered")) { exit 0 }
        if ($Last.status -eq "attempting") { Write-Warning "Previous operation outcome unknown; manual check required."; exit 75 }
    }
}
if ($Recover -or $SignedArchive) {
    # Never automatically reinstall over an explicitly restored version.
    $Consent = Join-Path $Release ($Component + "-auto.enabled")
    if (Test-Path -LiteralPath $Consent) { Remove-Item -LiteralPath $Consent -Force }
}
Save-ComponentState "attempting" -1
$Code = 1
try {
    $Child = Join-Path $PSScriptRoot ("deploy_" + $Component + ".ps1")
    $Args = @("-ExpectedHead", $Head)
    if ($SignedArchive) {
        $Child = Join-Path $PSScriptRoot "deploy_signed_obs.ps1"
        $Args += @("-Archive", $SignedArchive)
    }
    if ($Component -eq "android" -and $Automatic) { $Args += "-Automatic" }
    if ($MigrateLegacy) { $Args += "-MigrateLegacy" }
    if ($Recover) {
        if ($Component -eq "android") { $Args += "-ReleaseReservation" }
        else { $Args += "-Recover" }
    }
    & powershell -NoProfile -NonInteractive -ExecutionPolicy Bypass -File $Child @Args
    $Code = $LASTEXITCODE
} finally {
    $Status = if ($Code -eq 75) { "deferred" } elseif ($Code -eq 0 -and $Recover) { "recovered" } elseif ($Code -eq 0) { "success" } else { "failed" }
    Save-ComponentState $Status $Code
}
exit $Code
} finally {
    $StatusLease.Dispose()
    try { . (Join-Path $PSScriptRoot "builder_report.ps1"); Start-NikioReportWorker $Repo } catch {}
}
