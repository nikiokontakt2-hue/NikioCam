# Explicit production APK build; never installs on a phone or replaces DEV.
param(
    [Parameter(Mandatory=$true)][string]$Java,
    [Parameter(Mandatory=$true)][string]$ApksignerJar,
    [System.IO.FileStream]$BuildLease = $null,
    [ValidatePattern('^[0-9a-f]{32}$')][string]$RequestId = ""
)
$ErrorActionPreference = "Stop"
$Repo = Split-Path -Parent $PSScriptRoot
. (Join-Path $PSScriptRoot "build_lock.ps1")
. (Join-Path $PSScriptRoot "release_profile.ps1")
. (Join-Path $PSScriptRoot "android_sdk.ps1")
try { $Lease = Enter-NikioBuildLock $Repo $BuildLease } catch [System.IO.IOException] { exit 75 }
$Stage = $null
$Published = $false
try {
    Assert-NikioReceiverIdle
    if ($env:NIKIO_RELEASE_SIGNING -ne "1" -or $env:NIKIO_RELEASE_CERT_SHA256 -notmatch '^[0-9a-fA-F]{64}$') {
        throw "Explicit production signing and independently obtained certificate SHA256 required."
    }
    foreach ($Name in @("NIKIO_RELEASE_KEYSTORE","NIKIO_RELEASE_STORE_PASSWORD","NIKIO_RELEASE_KEY_ALIAS","NIKIO_RELEASE_KEY_PASSWORD")) {
        if (-not [Environment]::GetEnvironmentVariable($Name)) { throw "Local signing configuration incomplete." }
    }
    $Head = & git -C $Repo rev-parse HEAD
    if ($LASTEXITCODE -ne 0 -or $Head -notmatch '^[0-9a-f]{40}$') { throw "Invalid HEAD." }
    $Dirty = & git -C $Repo status --porcelain --untracked-files=no
    if ($LASTEXITCODE -ne 0 -or $Dirty) { throw "Clean checkout required." }
    $Version = [regex]::Match((Get-Content -Raw (Join-Path $Repo "app\build.gradle")), "versionName\s+\x27([0-9.]+-nikio)\x27")
    if (-not $Version.Success) { throw "Invalid version." }
    $Python = Join-Path $Repo "windows\receiver\.venv\Scripts\python.exe"
    foreach ($Tool in @($Python,$Java,$ApksignerJar)) {
        if (-not (Test-Path -LiteralPath $Tool -PathType Leaf)) { throw "Required local tool missing." }
    }
    $Java = (Resolve-Path -LiteralPath $Java).Path
    $ApksignerJar = (Resolve-Path -LiteralPath $ApksignerJar).Path
    $env:JAVA_HOME = Split-Path -Parent (Split-Path -Parent $Java)
    $Parent = Join-Path $Repo "release\production"
    New-Item -ItemType Directory -Force -Path $Parent | Out-Null
    $Stage = Join-Path $Parent (".stage-" + [Guid]::NewGuid().ToString("N"))
    New-Item -ItemType Directory -Path $Stage | Out-Null
    $Source = Join-Path $Repo "app\build\outputs\apk\release\app-release.apk"
    # A previous Gradle output must not be accepted as evidence of this build.
    if (Test-Path -LiteralPath $Source) {
        $Old = Get-Item -LiteralPath $Source -Force
        if ($Old.PSIsContainer -or ($Old.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
            throw "Unexpected previous APK output."
        }
        Remove-Item -LiteralPath $Source -Force
    }
    Initialize-NikioAndroidSdk $Repo
    Push-Location $Repo
    try {
        # No raw Gradle output in normal builder reports. No persistent daemon.
        & (Join-Path $Repo "gradlew.bat") assembleRelease --no-daemon --no-build-cache --rerun-tasks *> (Join-Path $Stage "gradle-local.log")
        if ($LASTEXITCODE -ne 0) { throw "Production Gradle build failed. Inspect locally; do not share raw logs." }
    } finally { Pop-Location; Clear-NikioSigningSecrets }
    $Dest = Join-Path $Stage ("NikioCam-Android-v" + $Version.Groups[1].Value + "-release.apk")
    & $Python (Join-Path $PSScriptRoot "release_signing.py") $Source $Dest $Java $ApksignerJar
    if ($LASTEXITCODE -ne 0) { throw "APK signature verification failed." }
    $Now = & git -C $Repo rev-parse HEAD
    if ($LASTEXITCODE -ne 0 -or $Now -cne $Head) { throw "HEAD changed." }
    $Dirty = & git -C $Repo status --porcelain --untracked-files=no
    if ($LASTEXITCODE -ne 0 -or $Dirty) { throw "Sources changed." }
    Remove-Item -LiteralPath (Join-Path $Stage "gradle-local.log") -Force
    @{sha=$Head; version=$Version.Groups[1].Value; apk_sha256=(Get-FileHash -LiteralPath $Dest -Algorithm SHA256).Hash;
        signer_sha256=$env:NIKIO_RELEASE_CERT_SHA256.ToLowerInvariant(); status="apk_verified_only"; device_test="pending"} |
        ConvertTo-Json | Set-Content -Encoding UTF8 -LiteralPath (Join-Path $Stage "receipt.json")
    if (-not $RequestId) { $RequestId = [Guid]::NewGuid().ToString("N") }
    $Final = Join-Path $Parent ("apk-" + $Head.Substring(0,12) + "-" + $RequestId)
    [IO.Directory]::Move($Stage,$Final)
    $Published = $true
    Write-Host "Verified production APK staged locally; full RELEASE remains incomplete."
} finally {
    # Never leave an unverified APK in the production output directory.
    if (-not $Published -and $Stage -and (Test-Path -LiteralPath $Stage)) {
        Remove-Item -LiteralPath $Stage -Recurse -Force -ErrorAction SilentlyContinue
    }
    Clear-NikioSigningSecrets
    Exit-NikioBuildLock $Lease
}
