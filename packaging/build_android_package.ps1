param(
    [switch]$Clean
)

$ErrorActionPreference = "Stop"
$Repo = Split-Path -Parent $PSScriptRoot
$ReleaseDir = Join-Path $Repo "release"
$Gradle = Join-Path $Repo "gradlew.bat"

if (-not (Test-Path $Gradle)) {
    throw "gradlew.bat nao encontrado em $Repo"
}

function Test-JavaHome([string]$Path) {
    if ([string]::IsNullOrWhiteSpace($Path)) { return $false }
    return (Test-Path (Join-Path $Path "bin\java.exe"))
}

function Configure-Java {
    # 1) Respeite JAVA_HOME existente quando ele for valido.
    if (Test-JavaHome $env:JAVA_HOME) {
        $env:Path = (Join-Path $env:JAVA_HOME "bin") + ";" + $env:Path
        Write-Host "Java detectado via JAVA_HOME: $env:JAVA_HOME"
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
                Write-Host "Java detectado pelo PATH: $env:JAVA_HOME"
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
            Write-Host "Java detectado no Android Studio: $env:JAVA_HOME"
            return
        }
    }

    throw @"
Java/JDK nao encontrado.

O Android Studio normalmente inclui um JBR em:
  C:\Program Files\Android\Android Studio\jbr

Se seu Android Studio estiver em outro local, defina JAVA_HOME antes de executar:
  `$env:JAVA_HOME = 'CAMINHO_DO_JDK'
  `$env:Path = "`$env:JAVA_HOME\bin;`$env:Path"
"@
}

Configure-Java

# Repos limpos normalmente nao carregam local.properties. Se o Android Studio
# ainda nao criou o arquivo, tente o SDK padrao do usuario atual.
$LocalProperties = Join-Path $Repo "local.properties"
if (-not (Test-Path $LocalProperties)) {
    $Sdk = Join-Path $env:LOCALAPPDATA "Android\Sdk"
    if (Test-Path $Sdk) {
        $escaped = $Sdk.Replace("\\", "\\\\").Replace(":", "\:")
        "sdk.dir=$escaped" | Set-Content -Encoding ASCII $LocalProperties
        Write-Host "local.properties criado com SDK: $Sdk"
    } else {
        throw "Android SDK nao encontrado. Abra o projeto uma vez no Android Studio ou defina local.properties."
    }
}

Push-Location $Repo
try {
    if ($Clean) {
        & $Gradle clean
        if ($LASTEXITCODE -ne 0) { throw "gradle clean falhou" }
    }

    Write-Host "Compilando APK instalavel do CamDroid..."
    & $Gradle assembleDebug
    if ($LASTEXITCODE -ne 0) { throw "assembleDebug falhou" }
} finally {
    Pop-Location
}

$Apk = Join-Path $Repo "app\build\outputs\apk\debug\app-debug.apk"
if (-not (Test-Path $Apk)) {
    throw "APK nao encontrado em $Apk"
}

New-Item -ItemType Directory -Force -Path $ReleaseDir | Out-Null
$VersionMatch = [regex]::Match((Get-Content -Raw (Join-Path $Repo "app\build.gradle")), "versionName\s+\x27([^\x27]+)\x27")
if (-not $VersionMatch.Success) { throw "Cannot determine Android versionName" }
$Out = Join-Path $ReleaseDir ("NikioCam-Android-v" + $VersionMatch.Groups[1].Value + "-debug.apk")
Copy-Item -Force $Apk $Out

Write-Host ""
Write-Host "OK: $Out" -ForegroundColor Green
Write-Host "Este APK usa assinatura debug e e ideal para nossos testes atuais."
Write-Host "A assinatura release definitiva sera configurada antes da distribuicao publica."
