param([switch]$Automatic, [switch]$ReleaseReservation, [string]$ExpectedHead = "")
$ErrorActionPreference = "Stop"
$Repo = Split-Path -Parent $PSScriptRoot
. (Join-Path $PSScriptRoot "build_lock.ps1")
. (Join-Path $PSScriptRoot "android_sdk.ps1")
try { $Lease = Enter-NikioBuildLock $Repo } catch [System.IO.IOException] { exit 75 }
try {
    if (Get-Process -Name NikioCam,CamDroid -ErrorAction SilentlyContinue) { Write-Host "Close receiver first."; exit 75 }
    $Head = & git -C $Repo rev-parse HEAD
    if ($LASTEXITCODE -ne 0 -or $Head -notmatch '^[0-9a-f]{40}$') { throw "Invalid HEAD." }
    if ($ExpectedHead -and $Head -cne $ExpectedHead) { exit 75 }
    $Dirty = & git -C $Repo status --porcelain --untracked-files=no
    if ($LASTEXITCODE -ne 0 -or $Dirty) { throw "Clean checkout required." }
    $Gradle = Get-Content -Raw (Join-Path $Repo "app\build.gradle")
    $Version = [regex]::Match($Gradle,"versionName\s+\x27([0-9.]+-nikio)\x27")
    $Code = [regex]::Match($Gradle,"versionCode\s+(\d+)")
    if (-not $Version.Success -or -not $Code.Success) { throw "Invalid version." }
    $Python = Join-Path $Repo "windows\receiver\.venv\Scripts\python.exe"
    if (-not (Test-Path -LiteralPath $Python)) { throw "Python environment missing." }
    # Recovery uses the resolved SDK when available; do not require new packages to release an existing reservation.
    try { $SdkRoot = Resolve-NikioAndroidSdk $Repo; if ($SdkRoot) { $env:ANDROID_HOME = $SdkRoot; $env:ANDROID_SDK_ROOT = $SdkRoot } } catch {}
    if ($ReleaseReservation) {
        & $Python (Join-Path $PSScriptRoot "builder_android.py") $Repo $Head $Version.Groups[1].Value $Code.Groups[1].Value "." "." --release
        exit $LASTEXITCODE
    }
    Configure-Java
    Initialize-NikioAndroidSdk $Repo
    $Java = Join-Path $env:JAVA_HOME "bin\java.exe"
    $Jar = Join-Path $env:ANDROID_HOME "build-tools\36.0.0\lib\apksigner.jar"
    $Python = Join-Path $Repo "windows\receiver\.venv\Scripts\python.exe"
    if (-not (Test-Path -LiteralPath $Python)) { throw "Build DEV first." }
    $Extra = @()
    if ($Automatic) { $Extra += "--automatic" }
    if ($ReleaseReservation) { $Extra += "--release" }
    & $Python (Join-Path $PSScriptRoot "builder_android.py") $Repo $Head $Version.Groups[1].Value $Code.Groups[1].Value $Java $Jar @Extra
    exit $LASTEXITCODE
} finally { Exit-NikioBuildLock $Lease }
