param([System.IO.FileStream]$BuildLease = $null)

$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "..\..\packaging\build_lock.ps1")
$Lease = Enter-NikioBuildLock (Split-Path -Parent (Split-Path -Parent $PSScriptRoot)) $BuildLease
try {
Push-Location $PSScriptRoot
try {

function Test-Python {
    param([string]$Exe, [string[]]$Arguments = @())
    # Windows PowerShell 5.1 treats redirected native stderr as an ErrorRecord.
    # A missing interpreter must be a failed probe, not a terminating exception.
    $ErrorActionPreference = "Continue"
    try {
        & $Exe @Arguments -c "import sys; sys.exit(0 if sys.version_info[:2] in ((3,12),(3,13)) and sys.maxsize > 2**32 else 1)" *> $null
        return ($LASTEXITCODE -eq 0)
    } catch {
        return $false
    }
}

function Find-Python {
    $py = Get-Command py.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($py -and $py.Source -notlike "*\Microsoft\WindowsApps\*") {
        foreach ($version in @("-3.12", "-3.13")) {
            if (Test-Python -Exe $py.Source -Arguments @($version)) { return @($py.Source, $version) }
        }
        if (Test-Python -Exe $py.Source) { return @($py.Source) }
    }
    # New installers may not yet be visible in the existing terminal PATH.
    foreach ($root in @("$env:LOCALAPPDATA\Programs\Python", "$env:ProgramFiles")) {
        foreach ($version in @("Python312", "Python313")) {
            $candidate = Join-Path (Join-Path $root $version) "python.exe"
            if ((Test-Path -LiteralPath $candidate) -and (Test-Python -Exe $candidate)) {
                return @($candidate)
            }
        }
    }
    foreach ($python in @(Get-Command python.exe -CommandType Application -All -ErrorAction SilentlyContinue)) {
        if ($python.Source -like "*\Microsoft\WindowsApps\*") { continue }
        if (Test-Python -Exe $python.Source) { return @($python.Source) }
    }
    throw "Brak Python 3.12/3.13 (64-bit). Uruchom: winget install --id Python.Python.3.12 -e . Nastepnie ponow builder."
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

} finally { Pop-Location }
} finally {
    Exit-NikioBuildLock $Lease
}
