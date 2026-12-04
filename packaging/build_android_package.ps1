param(
    [switch]$Clean,
    [System.IO.FileStream]$BuildLease = $null,
    [string]$EvidenceDir = ""
)

$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "build_lock.ps1")
. (Join-Path $PSScriptRoot "builder_report.ps1")
. (Join-Path $PSScriptRoot "android_sdk.ps1")
$Lease = Enter-NikioBuildLock (Split-Path -Parent $PSScriptRoot) $BuildLease
try {
$Repo = Split-Path -Parent $PSScriptRoot
$ReleaseDir = Join-Path $Repo "release"
$Gradle = Join-Path $Repo "gradlew.bat"

if (-not (Test-Path $Gradle)) {
    throw "Nie znaleziono gradlew.bat w $Repo"
}

Set-NikioDiagnosticStep $EvidenceDir "android" "jdk"
Configure-Java

# Run pure Java policy tests before packaging; no emulator or CI needed.
$Javac = Join-Path $env:JAVA_HOME "bin\javac.exe"
$Java = Join-Path $env:JAVA_HOME "bin\java.exe"
if (-not (Test-Path $Javac)) { throw "Brak javac. Wybierz pelne JDK Android Studio." }
$PolicyOutput = Join-Path $Repo "build\nikio-policy-tests"
New-Item -ItemType Directory -Force -Path $PolicyOutput | Out-Null
$PolicySource = Join-Path $Repo "app\src\main\java\com\wificamobs\app"
$PolicyTests = Join-Path $Repo "tests\java\com\wificamobs\app"
$Classes = @("AdaptiveExposure", "ThermalPolicy", "CongestionPolicy", "SelectionPolicy", "PowerPolicy", "FpsWindow", "SensorSample", "BitrateUiGate", "UpdateReservation")
$SourceFiles = @()
foreach ($Class in $Classes) {
    $SourceFiles += (Join-Path $PolicySource ($Class + ".java"))
    $SourceFiles += (Join-Path $PolicyTests ($Class + "Test.java"))
}
$SourceFiles += (Join-Path $PolicyTests "EnergyContinuityTest.java")
$SourceFiles += (Join-Path $PolicyTests "CongestionContinuityTest.java")
Set-NikioDiagnosticStep $EvidenceDir "android" "java-compile"
& $Javac -encoding UTF-8 -d $PolicyOutput @SourceFiles
if ($LASTEXITCODE -ne 0) { throw "Kompilacja testow polityk Android nie powiodla sie." }
Set-NikioDiagnosticStep $EvidenceDir "android" "java-tests"
$Run = 0; $Failed = @(); $TestErrors = 0
try {
    foreach ($Class in ($Classes + @("EnergyContinuity", "CongestionContinuity"))) {
        $Run++
        try {
            & $Java -cp $PolicyOutput ("com.wificamobs.app." + $Class + "Test")
        } catch {
            $TestErrors++
            throw
        }
        if ($LASTEXITCODE -ne 0) {
            $Failed += ($Class + "Test")
            throw "Nieudany test: $Class"
        }
    }
} finally {
    if ($EvidenceDir) {
        try {
            $testEvidence = [ordered]@{run=$Run; failures=$Failed.Count; errors=$TestErrors; skipped=0;
                expected_failures=0; unexpected_successes=0; successful=($Failed.Count -eq 0 -and $TestErrors -eq 0);
                failed_tests=@($Failed)}
            $file = Join-Path $EvidenceDir "android.json"
            $testEvidence | ConvertTo-Json -Compress | Set-Content -Encoding UTF8 -LiteralPath "$file.tmp"
            [IO.File]::Move("$file.tmp",$file)
        } catch { Write-Warning "Nie zapisano licznikow Android." }
    }
}

Set-NikioDiagnosticStep $EvidenceDir "android" "sdk"
Initialize-NikioAndroidSdk $Repo -EvidenceDir $EvidenceDir

Push-Location $Repo
try {
    if ($Clean) {
        Set-NikioDiagnosticStep $EvidenceDir "android" "gradle-clean"
        & $Gradle clean
        if ($LASTEXITCODE -ne 0) { throw "Blad gradle clean" }
    }

    Write-Host "Budowanie APK NikioCam..."
    Set-NikioDiagnosticStep $EvidenceDir "android" "gradle-debug"
    & $Gradle assembleDebug
    if ($LASTEXITCODE -ne 0) { throw "Blad assembleDebug" }
} finally {
    Pop-Location
}

Set-NikioDiagnosticStep $EvidenceDir "android" "apk-copy"
$Apk = Join-Path $Repo "app\build\outputs\apk\debug\app-debug.apk"
if (-not (Test-Path $Apk)) {
    throw "Nie znaleziono APK w $Apk"
}

New-Item -ItemType Directory -Force -Path $ReleaseDir | Out-Null
$VersionMatch = [regex]::Match((Get-Content -Raw (Join-Path $Repo "app\build.gradle")), "versionName\s+\x27([^\x27]+)\x27")
if (-not $VersionMatch.Success) { throw "Cannot determine Android versionName" }
$Out = Join-Path $ReleaseDir ("NikioCam-Android-v" + $VersionMatch.Groups[1].Value + "-debug.apk")
Copy-Item -Force $Apk $Out

Write-Host ""
Write-Host "OK: $Out" -ForegroundColor Green
Write-Host "APK ma podpis debug i sluzy do testow."
Write-Host "Podpis release wymaga osobnej konfiguracji."

} finally {
    Exit-NikioBuildLock $Lease
}
