param(
    [switch]$Clean,
    [System.IO.FileStream]$BuildLease = $null,
    [string]$EvidenceDir = ""
)

$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "build_lock.ps1")
. (Join-Path $PSScriptRoot "builder_report.ps1")
$Lease = Enter-NikioBuildLock (Split-Path -Parent $PSScriptRoot) $BuildLease
try {
$Repo = Split-Path -Parent $PSScriptRoot
$ReleaseDir = Join-Path $Repo "release"
$Gradle = Join-Path $Repo "gradlew.bat"

if (-not (Test-Path $Gradle)) {
    throw "Nie znaleziono gradlew.bat w $Repo"
}

function Test-JavaHome([string]$Path) {
    if ([string]::IsNullOrWhiteSpace($Path)) { return $false }
    return ((Test-Path (Join-Path $Path "bin\java.exe")) -and (Test-Path (Join-Path $Path "bin\javac.exe")))
}

function Configure-Java {
    # 1) Respeite JAVA_HOME existente quando ele for valido.
    if (Test-JavaHome $env:JAVA_HOME) {
        $env:Path = (Join-Path $env:JAVA_HOME "bin") + ";" + $env:Path
        Write-Host "Java wykryta przez JAVA_HOME: $env:JAVA_HOME"
        return
    }

    # 2) Se java ja estiver no PATH, tente derivar JAVA_HOME dele.
    $JavaCmd = Get-Command java.exe -ErrorAction SilentlyContinue
    if ($JavaCmd) {
        try {
            $JavaExe = (Get-Item $JavaCmd.Source).FullName
            $Derived = Split-Path -Parent (Split-Path -Parent $JavaExe)
            if (Test-JavaHome $Derived) {
                $env:JAVA_HOME = $Derived
                $env:Path = (Join-Path $env:JAVA_HOME "bin") + ";" + $env:Path
                Write-Host "Java wykryta przez PATH: $env:JAVA_HOME"
                return
            }
        } catch {
            # Continua para a deteccao do JBR do Android Studio.
        }
    }

    # 3) Android Studio traz um JDK/JBR proprio. Esse e o caminho mais comum
    #    e evita obrigar o usuario final/dev a instalar outro Java separado.
    $Candidates = @(
        (Join-Path $env:ProgramFiles "Android\Android Studio\jbr"),
        (Join-Path $env:ProgramFiles "Android\Android Studio\jre"),
        (Join-Path $env:LOCALAPPDATA "Programs\Android Studio\jbr"),
        (Join-Path $env:LOCALAPPDATA "Programs\Android Studio\jre")
    )

    foreach ($Candidate in $Candidates) {
        if (Test-JavaHome $Candidate) {
            $env:JAVA_HOME = $Candidate
            $env:Path = (Join-Path $env:JAVA_HOME "bin") + ";" + $env:Path
            Write-Host "Java wykryta w Android Studio: $env:JAVA_HOME"
            return
        }
    }

    throw @"
Nie znaleziono Java/JDK.

O Android Studio normalmente inclui um JBR em:
  C:\Program Files\Android\Android Studio\jbr

Se seu Android Studio estiver em outro local, defina JAVA_HOME antes de executar:
  `$env:JAVA_HOME = 'CAMINHO_DO_JDK'
  `$env:Path = "`$env:JAVA_HOME\bin;`$env:Path"
"@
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

# Repos limpos normalmente nao carregam local.properties. Se o Android Studio
# ainda nao criou o arquivo, tente o SDK padrao do usuario atual.
Set-NikioDiagnosticStep $EvidenceDir "android" "sdk"
$LocalProperties = Join-Path $Repo "local.properties"
if (-not (Test-Path $LocalProperties)) {
    $Sdk = Join-Path $env:LOCALAPPDATA "Android\Sdk"
    if (Test-Path $Sdk) {
        $escaped = $Sdk.Replace("\", "\\").Replace(":", "\:")
        "sdk.dir=$escaped" | Set-Content -Encoding ASCII $LocalProperties
        Write-Host "Utworzono local.properties z SDK: $Sdk"
    } else {
        throw "Nie znaleziono Android SDK. Otworz projekt w Android Studio lub ustaw local.properties."
    }
}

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
