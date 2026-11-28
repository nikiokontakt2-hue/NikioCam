$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

$pythonExe = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $pythonExe)) {
    throw "Execute setup_windows.ps1 antes."
}

$iconIco = Join-Path $PSScriptRoot "assets\CamDroid.ico"
$versionInfo = Join-Path $PSScriptRoot "version_info.txt"
$windowIcon16 = Join-Path $PSScriptRoot "assets\CamDroid-16.png"
$windowIcon32 = Join-Path $PSScriptRoot "assets\CamDroid-32.png"
$windowIcon48 = Join-Path $PSScriptRoot "assets\CamDroid-48.png"
$windowIcon64 = Join-Path $PSScriptRoot "assets\CamDroid-64.png"

if (-not (Test-Path $iconIco)) { throw "Icone Windows nao encontrado: $iconIco" }
foreach ($runtimeIcon in @($windowIcon16, $windowIcon32, $windowIcon48, $windowIcon64)) {
    if (-not (Test-Path $runtimeIcon)) { throw "Icone runtime nao encontrado: $runtimeIcon" }
}
if (-not (Test-Path $versionInfo)) { throw "Version info nao encontrado: $versionInfo" }

# Remove previous PyInstaller output/spec so Windows resources cannot be reused
# from a stale build.
Remove-Item -Recurse -Force -ErrorAction SilentlyContinue (Join-Path $PSScriptRoot "build")
Remove-Item -Recurse -Force -ErrorAction SilentlyContinue (Join-Path $PSScriptRoot "dist")
Remove-Item -Force -ErrorAction SilentlyContinue (Join-Path $PSScriptRoot "CamDroid.spec")

& $pythonExe -m pip install -r requirements.txt
if ($LASTEXITCODE -ne 0) { throw "Nie udalo sie zainstalowac zaleznosci." }
& $pythonExe -m unittest discover -s tests -v
if ($LASTEXITCODE -ne 0) { throw "Testy odbiornika nie przeszly." }
& $pythonExe -m pip install --upgrade pyinstaller
if ($LASTEXITCODE -ne 0) { throw "Nie udalo sie zainstalowac PyInstaller." }

$pyInstallerArgs = @(
    "-m", "PyInstaller",
    "--noconfirm",
    "--clean",
    "--windowed",
    "--onedir",
    "--name", "CamDroid",
    "--icon", $iconIco,
    "--version-file", $versionInfo,
    "--add-data", "$windowIcon16;assets",
    "--add-data", "$windowIcon32;assets",
    "--add-data", "$windowIcon48;assets",
    "--add-data", "$windowIcon64;assets",
    "--collect-all", "av",
    "--collect-all", "pyglet",
    "receiver.py"
)

& $pythonExe @pyInstallerArgs
if ($LASTEXITCODE -ne 0) {
    throw "Build do CamDroid Host falhou (exit code $LASTEXITCODE)."
}

Write-Host ""
Write-Host "Build pronto em: dist\CamDroid\CamDroid.exe" -ForegroundColor Green
Write-Host "Metadane wersji NikioCam dolaczone do EXE." -ForegroundColor Green
