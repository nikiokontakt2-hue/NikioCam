param(
    [switch]$RebuildHost,
    [switch]$RebuildPlugin,
    [System.IO.FileStream]$BuildLease = $null,
    [string]$CandidateRoot = "",
    [string]$CompilerSignTool = ""
)

$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "build_lock.ps1")
$Lease = Enter-NikioBuildLock (Split-Path -Parent $PSScriptRoot) $BuildLease
try {
$Repo = Split-Path -Parent $PSScriptRoot
$Receiver = Join-Path $Repo "windows\receiver"
$ObsPlugin = Join-Path $Repo "obs-plugin"
$ReleaseDir = Join-Path $Repo "release"
$HostExe = Join-Path $Receiver "dist\NikioCam\NikioCam.exe"
$PluginDll = Join-Path $ObsPlugin "dist\camdroid-audio.dll"
$IssFile = Join-Path $PSScriptRoot "CamDroid.iss"
$VersionMatch = [regex]::Match((Get-Content -Raw (Join-Path $Receiver "receiver.py")), 'APP_VERSION = "([^"]+)"')
if (-not $VersionMatch.Success) { throw "Brak wersji NikioCam" }
$Version = $VersionMatch.Groups[1].Value
$SetupExe = Join-Path $ReleaseDir "NikioCam-Setup-v$Version.exe"
$ShaFile = Join-Path $ReleaseDir "NikioCam-Setup-v$Version-SHA256.txt"

if ($CompilerSignTool -and -not $CandidateRoot) { throw "Production signing requires isolated candidate staging." }
if ($CandidateRoot) {
    if ($RebuildHost -or $RebuildPlugin) { throw "Candidate must not rebuild DEV." }
    $ReleaseDir = $CandidateRoot
    $HostExe = Join-Path $CandidateRoot "host\NikioCam.exe"
    $PluginDll = Join-Path $CandidateRoot "camdroid-audio.dll"
    $SetupExe = Join-Path $ReleaseDir "NikioCam-Setup-v$Version.exe"
    $ShaFile = Join-Path $ReleaseDir "NikioCam-Setup-v$Version-SHA256.txt"
    if (Test-Path -LiteralPath $SetupExe) { throw "Candidate output already exists." }
}
if (-not $CandidateRoot -and ($RebuildHost -or -not (Test-Path $HostExe))) {
    Write-Host "Compilando NikioCam Host..."
    & (Join-Path $Receiver "build_exe.ps1") -BuildLease $Lease.Stream
    if ($LASTEXITCODE -ne 0) { throw "Build do host falhou" }
}

if (-not $CandidateRoot -and ($RebuildPlugin -or -not (Test-Path $PluginDll))) {
    Write-Host "Compilando plugin OBS..."
    & (Join-Path $ObsPlugin "build_windows.ps1") -BuildLease $Lease.Stream
    if ($LASTEXITCODE -ne 0) { throw "Build do plugin OBS falhou" }
}

if (-not (Test-Path $HostExe)) { throw "NikioCam.exe nao encontrado: $HostExe" }
if (-not (Test-Path $PluginDll)) { throw "Plugin OBS nao encontrado: $PluginDll" }
if (-not (Test-Path $IssFile)) { throw "Script Inno Setup nao encontrado: $IssFile" }

$iscc = $null
$isccCandidates = @(
    # Winget / per-user install
    (Join-Path $env:LOCALAPPDATA "Programs\Inno Setup 6\ISCC.exe"),

    # Traditional machine-wide installs
    $(if (${env:ProgramFiles(x86)}) { Join-Path ${env:ProgramFiles(x86)} "Inno Setup 6\ISCC.exe" }),
    $(if ($env:ProgramFiles) { Join-Path $env:ProgramFiles "Inno Setup 6\ISCC.exe" }),

    # PATH, if available
    $(try { (Get-Command ISCC.exe -ErrorAction Stop).Source } catch { $null })
)

foreach ($candidate in $isccCandidates) {
    if ($candidate -and (Test-Path -LiteralPath $candidate)) {
        $iscc = [string]$candidate
        break
    }
}

if (-not $iscc) {
    throw "Inno Setup 6 nao encontrado. Verifique se ISCC.exe esta instalado via Winget, Program Files ou PATH."
}

if (-not $CandidateRoot) {
    # Never remove a previous installer to compile a replacement.
    $ReleaseDir = Join-Path $ReleaseDir ("installer-" + [Guid]::NewGuid().ToString("N"))
    $SetupExe = Join-Path $ReleaseDir "NikioCam-Setup-v$Version.exe"
    $ShaFile = Join-Path $ReleaseDir "NikioCam-Setup-v$Version-SHA256.txt"
}
New-Item -ItemType Directory -Force -Path $ReleaseDir | Out-Null

Write-Host "Gerando instalador com: $iscc"
if ($CandidateRoot) {
    $HostSource = Join-Path $CandidateRoot "host"
    $CompilerArgs = @("/Qp", "/DMyAppVersion=$Version", "/DMyHostSource=$HostSource", "/DMyPluginSource=$PluginDll", "/O$ReleaseDir")
    if ($CompilerSignTool) {
        $SignedUninstallerDir = Join-Path $CandidateRoot "signed-uninstaller"
        if (Test-Path -LiteralPath $SignedUninstallerDir) { throw "Signing cache must be new." }
        New-Item -ItemType Directory -Path $SignedUninstallerDir | Out-Null
        $PluginLocale = Join-Path $CandidateRoot "en-US.ini"
        if (-not (Test-Path -LiteralPath $PluginLocale -PathType Leaf)) { throw "Sealed OBS locale missing." }
        $CompilerArgs += @("/DMyPluginLocale=$PluginLocale", "/DNikioProductionSigning=1", "/DNikioSignedUninstallerDir=$SignedUninstallerDir", ("/Snikio_release=" + $CompilerSignTool))
    }
    & $iscc @CompilerArgs $IssFile
} else {
    & $iscc "/Qp" "/DMyAppVersion=$Version" "/O$ReleaseDir" $IssFile
}
if ($LASTEXITCODE -ne 0) {
    throw "Inno Setup falhou (exit code $LASTEXITCODE)."
}

if (-not (Test-Path $SetupExe)) {
    throw "Instalador nao foi encontrado em: $SetupExe"
}

$hash = (Get-FileHash -Algorithm SHA256 $SetupExe).Hash.ToLowerInvariant()
"$hash  NikioCam-Setup-v$Version.exe" | Set-Content -Encoding ASCII $ShaFile

Write-Host ""
Write-Host "OK: $SetupExe" -ForegroundColor Green
Write-Host "SHA256: $hash"
Write-Host "O instalador inclui NikioCam Host + runtime + plugin nativo do OBS." -ForegroundColor Green

} finally {
    Exit-NikioBuildLock $Lease
}
