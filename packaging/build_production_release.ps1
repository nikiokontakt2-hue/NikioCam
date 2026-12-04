# Explicit signed distribution. No DEV replacement, deployment, or publication.
param(
    [Parameter(Mandatory=$true)][string]$ApkDirectory,
    [Parameter(Mandatory=$true)][string]$Java,
    [Parameter(Mandatory=$true)][string]$ApksignerJar,
    [Parameter(Mandatory=$true)][string]$SignTool,
    [Parameter(Mandatory=$true)][ValidatePattern('^[0-9a-fA-F]{40}$')][string]$WindowsThumbprint,
    [Parameter(Mandatory=$true)][string]$TimestampUrl,
    [System.IO.FileStream]$BuildLease = $null
)
$ErrorActionPreference = "Stop"
$Repo = Split-Path -Parent $PSScriptRoot
. (Join-Path $PSScriptRoot "build_lock.ps1")
. (Join-Path $PSScriptRoot "builder_report.ps1")
try { $Lease = Enter-NikioBuildLock $Repo $BuildLease } catch [System.IO.IOException] { exit 75 }
$Stage = ""; $Sha = ""; $Version = ""; $ReportStage = "preflight"
$ReportStep = "release-inputs"; $Code = 1
$Clock = [Diagnostics.Stopwatch]::StartNew()
function Assert-ProductionHead {
    $Now = & git -C $Repo rev-parse HEAD
    if ($LASTEXITCODE -ne 0 -or $Now -cne $Sha) { throw "Production source changed." }
    $Dirty = & git -C $Repo status --porcelain --untracked-files=no
    if ($LASTEXITCODE -ne 0 -or $Dirty) { throw "Production requires clean tracked sources." }
}
function Verify-ProductionWindows([string]$Path) {
    $Before = (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant()
    $Signature = Get-AuthenticodeSignature -LiteralPath $Path
    if ($Signature.Status -ne "Valid" -or -not $Signature.SignerCertificate -or -not $Signature.TimeStamperCertificate) {
        throw "Trusted timestamped Windows signature required."
    }
    $Hasher = [Security.Cryptography.SHA256]::Create()
    try { $Pin = ([BitConverter]::ToString($Hasher.ComputeHash($Signature.SignerCertificate.RawData))).Replace("-","").ToLowerInvariant() }
    finally { $Hasher.Dispose() }
    if ($Pin -cne $env:NIKIO_WINDOWS_CERT_SHA256.ToLowerInvariant()) { throw "Windows signer pin mismatch." }
    if ((Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant() -cne $Before) { throw "Signed file changed during verification." }
    return $Before
}
function Sign-ProductionWindows([string]$Path) {
    # Use a certificate already installed in the current user's store; no secret arguments.
    & $SignTool sign /sha1 $WindowsThumbprint /fd SHA256 /tr $TimestampUrl /td SHA256 $Path | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "Windows signing failed." }
    return (Verify-ProductionWindows $Path)
}
try {
    Assert-NikioReceiverIdle
    $Head = & git -C $Repo rev-parse HEAD
    if ($LASTEXITCODE -ne 0 -or $Head -cnotmatch '^[0-9a-f]{40}$') { throw "Invalid source HEAD." }
    $match = [regex]::Match((Get-Content -Raw -LiteralPath (Join-Path $Repo "app\build.gradle")), "versionName\s+\x27([0-9.]+-nikio)\x27")
    if (-not $match.Success) { throw "Invalid version." }
    $Sha = $Head; $Version = $match.Groups[1].Value
    Assert-ProductionHead
    if ($env:NIKIO_RELEASE_CERT_SHA256 -notmatch '^[0-9a-fA-F]{64}$' -or
        $env:NIKIO_WINDOWS_CERT_SHA256 -notmatch '^[0-9a-fA-F]{64}$') { throw "Independent APK and Windows signer pins required." }
    $Uri = [Uri]$TimestampUrl
    if (-not $Uri.IsAbsoluteUri -or $Uri.Scheme -ne "https" -or $Uri.UserInfo -or $Uri.Query -or $Uri.Fragment) { throw "Explicit HTTPS timestamp endpoint required." }
    $Python = Join-Path $Repo "windows\receiver\.venv\Scripts\python.exe"
    foreach ($Tool in @($Python,$Java,$ApksignerJar,$SignTool)) {
        if (-not (Test-Path -LiteralPath $Tool -PathType Leaf)) { throw "Required local signing tool missing." }
    }
    $Java = (Resolve-Path -LiteralPath $Java).Path
    $ApksignerJar = (Resolve-Path -LiteralPath $ApksignerJar).Path
    $SignTool = (Resolve-Path -LiteralPath $SignTool).Path
    $ApkDirectory = (Resolve-Path -LiteralPath $ApkDirectory).Path
    # Inno expands $q to quotes and $f to the file it is signing. Never accept
    # a free-form signing command from the environment or an untrusted report.
    if ($SignTool -match '["$\r\n]' -or $TimestampUrl -notmatch '^https://[A-Za-z0-9:/._-]+$') {
        throw "Unsafe compiler signing argument."
    }
    $CompilerSignTool = '$q' + $SignTool + '$q sign /sha1 ' + $WindowsThumbprint + ' /fd SHA256 /tr $q' + $TimestampUrl + '$q /td SHA256 $f'
    $Tool = Join-Path $PSScriptRoot "production_release.py"
    $Parent = Join-Path $Repo "release\production"
    New-Item -ItemType Directory -Force -Path $Parent | Out-Null
    $Stage = Join-Path $Parent (".stage-distribution-" + [Guid]::NewGuid().ToString("N"))
    New-Item -ItemType Directory -Path $Stage | Out-Null
    $ReportStep = "production-apk"
    & $Python $Tool prepare $Repo $Stage $Sha $Version $ApkDirectory $Java $ApksignerJar
    if ($LASTEXITCODE -ne 0) { $Code = $LASTEXITCODE; throw "Current DEV or production APK verification failed." }
    Write-Host "NIKIO_STAGE RELEASE 3/5 OBS i podpisy Windows"
    $ReportStage = "installer"; $ReportStep = "obs-build"
    & (Join-Path $Repo "obs-plugin\build_windows.ps1") -BuildLease $Lease.Stream -OutputDirectory $Stage
    if ($LASTEXITCODE -ne 0) { $Code = $LASTEXITCODE; throw "Production OBS build failed." }
    $ReportStep = "windows-sign-inputs"
    $HostExe = Join-Path $Stage "host\NikioCam.exe"
    $Plugin = Join-Path $Stage "camdroid-audio.dll"
    Copy-Item -LiteralPath (Join-Path $Repo "obs-plugin\data\locale\en-US.ini") -Destination (Join-Path $Stage "en-US.ini")
    $HostHash = Sign-ProductionWindows $HostExe
    $PluginHash = Sign-ProductionWindows $Plugin
    & $Python $Tool seal $Repo $Stage $Sha $Version $HostHash $PluginHash
    if ($LASTEXITCODE -ne 0) { $Code = $LASTEXITCODE; throw "Production input sealing failed." }
    Write-Host "NIKIO_STAGE RELEASE 4/5 Podpisany instalator"
    $ReportStep = "installer-build"
    Assert-ProductionHead
    & (Join-Path $PSScriptRoot "build_installer.ps1") -BuildLease $Lease.Stream -CandidateRoot $Stage -CompilerSignTool $CompilerSignTool
    if ($LASTEXITCODE -ne 0) { $Code = $LASTEXITCODE; throw "Production installer build failed." }
    $ReportStep = "windows-sign-setup"
    $Setup = Join-Path $Stage ("NikioCam-Setup-v" + $Version.Replace("-nikio","") + ".exe")
    $SetupHash = Verify-ProductionWindows $Setup
    if ((Verify-ProductionWindows $HostExe) -cne $HostHash -or (Verify-ProductionWindows $Plugin) -cne $PluginHash) {
        throw "Signed installer inputs changed."
    }
    Write-Host "NIKIO_STAGE RELEASE 5/5 Pakiet i integralnosc"
    $ReportStage = "distribution"; $ReportStep = "production-package"
    Assert-ProductionHead
    & $Python $Tool package $Repo $Stage $Sha $Version $SetupHash
    if ($LASTEXITCODE -ne 0) { $Code = $LASTEXITCODE; throw "Signed distribution assembly failed." }
    Save-NikioReport $Repo "RELEASE" $Sha $Version $ReportStage "incomplete" 0 "" $ReportStep $Clock.ElapsedMilliseconds
    Write-Host "Signed candidate assembled locally. Installer/uninstaller signing configured at compilation; installed uninstaller and device acceptance remain unverified."
} catch [System.OperationCanceledException] {
    if ($BuildLease) { throw }
    exit 75
} catch {
    if ($Sha) { Save-NikioReport $Repo "RELEASE" $Sha $Version $ReportStage "failed" $Code "" $ReportStep $Clock.ElapsedMilliseconds }
    throw
} finally {
    if ($Stage) { Remove-Item -LiteralPath $Stage -Recurse -Force -ErrorAction SilentlyContinue }
    Exit-NikioBuildLock $Lease
    Start-NikioReportWorker $Repo
}
