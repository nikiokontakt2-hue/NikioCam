param(
    [switch]$Clean,
    [System.IO.FileStream]$BuildLease = $null,
    [string]$OutputDirectory = ""
)

$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "..\packaging\build_lock.ps1")
$Lease = Enter-NikioBuildLock (Split-Path -Parent $PSScriptRoot) $BuildLease
try {
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Bootstrap = Join-Path $Root ".build-bootstrap"
$Stage = Join-Path $Bootstrap "project"
$Zip = Join-Path $Bootstrap "obs-plugintemplate.zip"
$Extract = Join-Path $Bootstrap "template"
$Dist = if ($OutputDirectory) { $OutputDirectory } else { Join-Path $Root "dist" }

function Fail($Message) {
    Write-Host "ERRO: $Message" -ForegroundColor Red
    throw $Message
}

$cmake = Get-Command cmake -ErrorAction SilentlyContinue
if (-not $cmake) {
    Fail "CMake 3.28+ nao foi encontrado. Instale CMake e reabra o PowerShell."
}

# Detecta automaticamente Visual Studio com toolchain C++.
$vswhere = Join-Path ${env:ProgramFiles(x86)} "Microsoft Visual Studio\Installer\vswhere.exe"
$vsPath = $null
$vsVersion = $null
$generator = $null

if (Test-Path $vswhere) {
    $vsPath = (& $vswhere -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath | Select-Object -First 1)
    $vsVersion = (& $vswhere -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationVersion | Select-Object -First 1)
}

if ($vsVersion) {
    $majorText = ($vsVersion -split '\.')[0]
    $major = 0
    [void][int]::TryParse($majorText, [ref]$major)

    if ($major -ge 18) {
        $generator = "Visual Studio 18 2026"
    } elseif ($major -eq 17) {
        $generator = "Visual Studio 17 2022"
    }
}

# Fallback pelo caminho da instalacao (ex.: C:\Program Files\Microsoft Visual Studio\18\Community).
if (-not $generator -and $vsPath) {
    if ($vsPath -match '\\18(\\|$)') {
        $generator = "Visual Studio 18 2026"
    } elseif ($vsPath -match '\\2022(\\|$)' -or $vsPath -match '\\17(\\|$)') {
        $generator = "Visual Studio 17 2022"
    }
}

if (-not $generator) {
    Fail "Visual Studio com Desktop development with C++ nao foi detectado pelo vswhere."
}

Write-Host "Visual Studio detectado: $vsPath"
if ($vsVersion) { Write-Host "Versao detectada: $vsVersion" }
Write-Host "Gerador CMake: $generator"

if ($Clean -and (Test-Path $Bootstrap)) {
    Remove-Item -Recurse -Force $Bootstrap
}

New-Item -ItemType Directory -Force -Path $Bootstrap | Out-Null
New-Item -ItemType Directory -Force -Path $Dist | Out-Null

$templateUrl = "https://github.com/obsproject/obs-plugintemplate/archive/refs/heads/master.zip"
if (-not (Test-Path $Zip)) {
    Write-Host "Baixando infraestrutura oficial obs-plugintemplate..."
    Invoke-WebRequest -Uri $templateUrl -OutFile $Zip -UseBasicParsing
}

if (-not (Test-Path $Extract)) {
    Write-Host "Extraindo template..."
    New-Item -ItemType Directory -Force -Path $Extract | Out-Null
    Expand-Archive -Path $Zip -DestinationPath $Extract -Force
}

$templateRoot = Get-ChildItem -Path $Extract -Directory | Where-Object { $_.Name -like "obs-plugintemplate-*" } | Select-Object -First 1
if (-not $templateRoot) {
    Fail "Nao consegui localizar a pasta extraida do obs-plugintemplate."
}

if (Test-Path $Stage) {
    Remove-Item -Recurse -Force $Stage
}
New-Item -ItemType Directory -Force -Path $Stage | Out-Null

Copy-Item -Recurse -Force (Join-Path $templateRoot.FullName "cmake") $Stage
Copy-Item -Recurse -Force (Join-Path $templateRoot.FullName "build-aux") $Stage
Copy-Item -Force (Join-Path $Root "CMakeLists.txt") $Stage
Copy-Item -Force (Join-Path $Root "CMakePresets.json") $Stage
Copy-Item -Force (Join-Path $Root "buildspec.json") $Stage
Copy-Item -Recurse -Force (Join-Path $Root "src") $Stage

# O preset do patch permanece portavel; aqui substituimos pelo gerador encontrado no PC.
$stagePresets = Join-Path $Stage "CMakePresets.json"
$presets = Get-Content -Raw -Path $stagePresets | ConvertFrom-Json
$presets.configurePresets[0].generator = $generator
$presets.configurePresets[0].architecture = "x64"
$presets | ConvertTo-Json -Depth 20 | Set-Content -Encoding UTF8 -Path $stagePresets

Push-Location $Stage
try {
    Write-Host "Configurando plugin para Windows x64 com $generator..."
    & cmake --preset windows-x64
    if ($LASTEXITCODE -ne 0) { Fail "Falha na configuracao CMake com $generator." }

    Write-Host "Compilando plugin..."
    & cmake --build --preset windows-x64
    if ($LASTEXITCODE -ne 0) { Fail "Falha na compilacao do plugin." }
    & ctest --test-dir (Join-Path $Stage "build_x64") -C RelWithDebInfo --output-on-failure
    if ($LASTEXITCODE -ne 0) { Fail "NikioCam: test zegara OBS nie powiodl sie." }
} finally {
    Pop-Location
}

$dll = Get-ChildItem -Path (Join-Path $Stage "build_x64") -Recurse -Filter "camdroid-audio.dll" -File | Select-Object -First 1
if (-not $dll) {
    Fail "A compilacao terminou, mas camdroid-audio.dll nao foi encontrado."
}

$destDll = Join-Path $Dist "camdroid-audio.dll"
Copy-Item -Force $dll.FullName $destDll
Write-Host ""
Write-Host "OK: $destDll" -ForegroundColor Green
Write-Host "Agora execute: .\install_windows.ps1"

} finally {
    Exit-NikioBuildLock $Lease
}
