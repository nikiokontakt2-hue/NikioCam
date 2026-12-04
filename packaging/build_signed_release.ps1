# Explicit signed distribution, using one checkout lock and no secret arguments.
param([ValidatePattern('^([0-9a-f]{40})?$')][string]$ExpectedHead = "")
$ErrorActionPreference = "Stop"
$Repo = Split-Path -Parent $PSScriptRoot
. (Join-Path $PSScriptRoot "build_lock.ps1")
. (Join-Path $PSScriptRoot "builder_report.ps1")
. (Join-Path $PSScriptRoot "release_profile.ps1")
try { $Lease = Enter-NikioBuildLock $Repo } catch [System.IO.IOException] { exit 75 }
$Sha = ""; $Version = ""; $Step = "release-inputs"; $Delegated = $false
$Clock = [Diagnostics.Stopwatch]::StartNew()
$OldSigning = $env:NIKIO_RELEASE_SIGNING
$OldJava = $env:JAVA_HOME
try {
    Assert-NikioReceiverIdle
    if (Test-Path -LiteralPath (Join-Path $Repo "release\host-recovery.hold")) { exit 75 }
    $Head = & git -C $Repo rev-parse HEAD
    if ($LASTEXITCODE -ne 0 -or $Head -cnotmatch '^[0-9a-f]{40}$') { throw "Invalid source HEAD." }
    if ($ExpectedHead -and $Head -cne $ExpectedHead) { exit 75 }
    $Branch = & git -C $Repo branch --show-current
    if ($LASTEXITCODE -ne 0 -or $Branch -cne "main") { throw "Production requires main." }
    $Dirty = & git -C $Repo status --porcelain --untracked-files=no
    if ($LASTEXITCODE -ne 0 -or $Dirty) { throw "Production requires clean tracked sources." }
    $match = [regex]::Match((Get-Content -Raw -LiteralPath (Join-Path $Repo "app\build.gradle")), "versionName\s+\x27([0-9.]+-nikio)\x27")
    if (-not $match.Success) { throw "Invalid version." }
    $Sha = $Head; $Version = $match.Groups[1].Value
    $Python = Join-Path $Repo "windows\receiver\.venv\Scripts\python.exe"
    if (-not (Test-Path -LiteralPath $Python -PathType Leaf)) { throw "Complete DEV first." }
    Write-Host "NIKIO_STAGE RELEASE 1/5 Konfiguracja podpisow i DEV"
    Import-NikioReleaseProfile $Repo "Build"
    foreach ($Name in @("NIKIO_RELEASE_JAVA","NIKIO_RELEASE_APKSIGNER_JAR","NIKIO_RELEASE_SIGNTOOL","NIKIO_WINDOWS_CERT_THUMBPRINT","NIKIO_RELEASE_TIMESTAMP_URL","NIKIO_RELEASE_KEYSTORE","NIKIO_RELEASE_STORE_PASSWORD","NIKIO_RELEASE_KEY_ALIAS","NIKIO_RELEASE_KEY_PASSWORD","NIKIO_RELEASE_CERT_SHA256","NIKIO_WINDOWS_CERT_SHA256")) {
        if (-not [Environment]::GetEnvironmentVariable($Name)) { throw "Missing local signing configuration: $Name" }
    }
    $Java = $env:NIKIO_RELEASE_JAVA
    $Jar = $env:NIKIO_RELEASE_APKSIGNER_JAR
    $SignTool = $env:NIKIO_RELEASE_SIGNTOOL
    $Thumbprint = $env:NIKIO_WINDOWS_CERT_THUMBPRINT
    $Timestamp = $env:NIKIO_RELEASE_TIMESTAMP_URL
    foreach ($Path in @($Java,$Jar,$SignTool,$env:NIKIO_RELEASE_KEYSTORE)) {
        if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) { throw "Required signing tool or keystore missing." }
    }
    if ($Thumbprint -notmatch '^[0-9a-fA-F]{40}$' -or
        $env:NIKIO_RELEASE_CERT_SHA256 -notmatch '^[0-9a-fA-F]{64}$' -or
        $env:NIKIO_WINDOWS_CERT_SHA256 -notmatch '^[0-9a-fA-F]{64}$') { throw "Invalid independent signing pins." }
    $Uri = [Uri]$Timestamp
    if (-not $Uri.IsAbsoluteUri -or $Uri.Scheme -ne "https" -or $Uri.UserInfo -or $Uri.Query -or $Uri.Fragment -or $Timestamp -notmatch '^https://[A-Za-z0-9:/._-]+$') { throw "Explicit HTTPS timestamp endpoint required." }
    $Java = (Resolve-Path -LiteralPath $Java).Path
    $Jar = (Resolve-Path -LiteralPath $Jar).Path
    $SignTool = (Resolve-Path -LiteralPath $SignTool).Path
    if ($SignTool -match '["$\r\n]') { throw "Unsafe signing tool path." }
    $Certificate = Get-Item -LiteralPath ("Cert:\CurrentUser\My\" + $Thumbprint) -ErrorAction Stop
    if (-not $Certificate.HasPrivateKey -or $Certificate.NotBefore -gt (Get-Date) -or $Certificate.NotAfter -lt (Get-Date)) { throw "Current signing certificate with private key required." }
    $Hasher = [Security.Cryptography.SHA256]::Create()
    try { $Pin = ([BitConverter]::ToString($Hasher.ComputeHash($Certificate.RawData))).Replace("-","").ToLowerInvariant() }
    finally { $Hasher.Dispose() }
    if ($Pin -cne $env:NIKIO_WINDOWS_CERT_SHA256.ToLowerInvariant()) { throw "Windows signer pin mismatch." }
    $Step = "dev-snapshot"
    & $Python (Join-Path $PSScriptRoot "release_integrity.py") verify $Repo $Sha $Version
    if ($LASTEXITCODE -ne 0) { throw "Current DEV integrity verification failed." }
    Write-Host "NIKIO_STAGE RELEASE 2/5 Podpisany APK"
    $Step = "production-apk"
    $RequestId = [Guid]::NewGuid().ToString("N")
    $env:NIKIO_RELEASE_SIGNING = "1"
    & (Join-Path $PSScriptRoot "build_signed_apk.ps1") -Java $Java -ApksignerJar $Jar -BuildLease $Lease.Stream -RequestId $RequestId
    Clear-NikioSigningSecrets
    $env:NIKIO_RELEASE_SIGNING = $OldSigning
    $ApkDirectory = Join-Path (Join-Path $Repo "release\production") ("apk-" + $Sha.Substring(0,12) + "-" + $RequestId)
    if (-not (Test-Path -LiteralPath (Join-Path $ApkDirectory "receipt.json") -PathType Leaf)) { throw "Verified APK receipt for this request missing." }
    $Now = & git -C $Repo rev-parse HEAD
    if ($LASTEXITCODE -ne 0 -or $Now -cne $Sha) { throw "Source changed after APK build." }
    $Delegated = $true
    & (Join-Path $PSScriptRoot "build_production_release.ps1") -ApkDirectory $ApkDirectory -Java $Java -ApksignerJar $Jar -SignTool $SignTool -WindowsThumbprint $Thumbprint -TimestampUrl $Timestamp -BuildLease $Lease.Stream
    exit 0
} catch [System.OperationCanceledException] {
    exit 75
} catch {
    if ($Sha -and -not $Delegated) { Save-NikioReport $Repo "RELEASE" $Sha $Version "preflight" "failed" 1 "" $Step $Clock.ElapsedMilliseconds }
    Write-Host "Production RELEASE failed at $Step. $($_.Exception.Message)"
    exit 1
} finally {
    Clear-NikioSigningSecrets
    $env:NIKIO_RELEASE_SIGNING = $OldSigning
    $env:JAVA_HOME = $OldJava
    Exit-NikioBuildLock $Lease
    Start-NikioReportWorker $Repo
}
