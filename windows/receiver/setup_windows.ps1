$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

function Find-Python {
    $py = Get-Command py -ErrorAction SilentlyContinue
    if ($py) {
        & py -3.12 --version *> $null
        if ($LASTEXITCODE -eq 0) { return @("py", "-3.12") }
        & py -3.13 --version *> $null
        if ($LASTEXITCODE -eq 0) { return @("py", "-3.13") }
        & py --version *> $null
        if ($LASTEXITCODE -eq 0) { return @("py") }
    }
    $python = Get-Command python -ErrorAction SilentlyContinue
    if ($python) {
        & python --version *> $null
        if ($LASTEXITCODE -eq 0) { return @("python") }
    }
    throw "Nie znaleziono Pythona. Zainstaluj Python 3.12 lub 3.13 i ponow."
}

# PowerShell unwraps a one-element function result into a string.
# Always collect the result as an array, otherwise [0] is the character 'p'.
$launcher = @(Find-Python)
if ($launcher.Count -lt 1 -or $launcher.Count -gt 2) {
    throw "Nieprawidlowe polecenie Pythona."
}
Write-Host ("Wybrany Python: " + ($launcher -join " "))
Write-Host "Tworzenie srodowiska lokalnego..."
if ($launcher.Count -eq 2) {
    & $launcher[0] $launcher[1] -m venv .venv
} else {
    & $launcher[0] -m venv .venv
}

$pythonExe = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if ($LASTEXITCODE -ne 0 -or -not (Test-Path $pythonExe)) { throw "Nie udalo sie utworzyc venv." }
& $pythonExe -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) { throw "Nie udalo sie zaktualizowac pip." }
& $pythonExe -m pip install -r requirements.txt
if ($LASTEXITCODE -ne 0) { throw "Nie udalo sie zainstalowac zaleznosci." }

Write-Host ""
Write-Host "Gotowe. Uruchom run_receiver.bat" -ForegroundColor Green
