$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "atomic_file.ps1")
$Root = Join-Path ([IO.Path]::GetTempPath()) ("nikio atomic " + [Guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $Root | Out-Null
try {
    $Dest = Join-Path $Root "state.json"
    $Temp = Join-Path $Root "state.tmp"
    [IO.File]::WriteAllText($Temp,"first")
    Publish-NikioAtomicFile $Temp $Dest
    if ([IO.File]::ReadAllText($Dest) -cne "first" -or (Test-Path -LiteralPath $Temp)) { throw "Initial publication failed." }
    [IO.File]::WriteAllText($Temp,"second")
    Publish-NikioAtomicFile $Temp $Dest
    if ([IO.File]::ReadAllText($Dest) -cne "second" -or (Test-Path -LiteralPath $Temp)) { throw "Atomic replacement failed." }
    $Failed = $false
    try { Publish-NikioAtomicFile $Temp $Dest } catch { $Failed = $true }
    if (-not $Failed -or [IO.File]::ReadAllText($Dest) -cne "second") { throw "Failed publication did not preserve current file." }
    if (@(Get-ChildItem -LiteralPath $Root -Filter ".nikio-replace-*.bak").Count) { throw "Unexpected backup after successful replacement." }
    Write-Host "PASS: atomic file publication / replacement / failure preservation."
} finally { Remove-Item -LiteralPath $Root -Recurse -Force -ErrorAction SilentlyContinue }
