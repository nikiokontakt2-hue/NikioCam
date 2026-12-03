param([switch]$Automatic, [switch]$ReleaseReservation, [string]$ExpectedHead = "")
$ErrorActionPreference = "Stop"
$Repo = Split-Path -Parent $PSScriptRoot
. (Join-Path $PSScriptRoot "build_lock.ps1")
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
    if ($ReleaseReservation) {
        & $Python (Join-Path $PSScriptRoot "builder_android.py") $Repo $Head $Version.Groups[1].Value $Code.Groups[1].Value "." "." --release
        exit $LASTEXITCODE
    }
    $Java = $null
    if ($env:JAVA_HOME) { $Java = Join-Path $env:JAVA_HOME "bin\java.exe" }
    if (-not $Java -or -not (Test-Path -LiteralPath $Java)) {
        $cmd = Get-Command java.exe -ErrorAction SilentlyContinue
        if ($cmd) { $Java = $cmd.Source }
        else { $Java = Join-Path $env:ProgramFiles "Android\Android Studio\jbr\bin\java.exe" }
    }
    if (-not (Test-Path -LiteralPath $Java)) { throw "Java not found." }
    $Jar = $null
    foreach ($Sdk in @($env:ANDROID_HOME,$env:ANDROID_SDK_ROOT,(Join-Path $env:LOCALAPPDATA "Android\Sdk"))) {
        if (-not $Sdk) { continue }
        $Tools = Join-Path $Sdk "build-tools"
        if (-not (Test-Path -LiteralPath $Tools)) { continue }
        foreach ($Dir in (Get-ChildItem -LiteralPath $Tools -Directory | Sort-Object Name -Descending)) {
            $Candidate = Join-Path $Dir.FullName "lib\apksigner.jar"
            if (Test-Path -LiteralPath $Candidate) { $Jar = $Candidate; break }
        }
        if ($Jar) { break }
    }
    if (-not $Jar) { throw "Android SDK apksigner.jar not found." }
    $Python = Join-Path $Repo "windows\receiver\.venv\Scripts\python.exe"
    if (-not (Test-Path -LiteralPath $Python)) { throw "Build DEV first." }
    $Extra = @()
    if ($Automatic) { $Extra += "--automatic" }
    if ($ReleaseReservation) { $Extra += "--release" }
    & $Python (Join-Path $PSScriptRoot "builder_android.py") $Repo $Head $Version.Groups[1].Value $Code.Groups[1].Value $Java $Jar @Extra
    exit $LASTEXITCODE
} finally { Exit-NikioBuildLock $Lease }
