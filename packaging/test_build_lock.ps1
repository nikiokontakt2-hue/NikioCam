# Non-destructive standalone lock regression test (Windows PowerShell).
$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "build_lock.ps1")
$Root = Join-Path ([IO.Path]::GetTempPath()) ("nikio-lock-" + [Guid]::NewGuid().ToString("N"))
$Outer = $null
try {
    $Outer = Enter-NikioBuildLock $Root
    $Inner = Enter-NikioBuildLock $Root $Outer.Stream
    if ($Inner.Owned -or -not [object]::ReferenceEquals($Outer.Stream,$Inner.Stream)) { throw "Nested lease failed" }
    Exit-NikioBuildLock $Inner
    $Denied = $false
    try {
        $Other = Enter-NikioBuildLock $Root
        Exit-NikioBuildLock $Other
    } catch [IO.IOException] { $Denied = $true }
    if (-not $Denied) { throw "Second lease was not denied" }
    Exit-NikioBuildLock $Outer
    $Outer = $null
    $Again = Enter-NikioBuildLock $Root
    Exit-NikioBuildLock $Again
    Write-Host "PASS: nested ownership, exclusion and release"
} finally {
    if ($Outer) { Exit-NikioBuildLock $Outer }
    Remove-Item -Recurse -Force -LiteralPath $Root -ErrorAction SilentlyContinue
}
