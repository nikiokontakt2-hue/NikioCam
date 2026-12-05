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

# Stub only the process query, without starting or terminating any real process.
& {
    $script:FakeHostProcesses = @()
    function Get-Process {
        param([string[]]$Name)
        foreach ($ProcessName in $Name) {
            if ($ProcessName -in $script:FakeHostProcesses) { return @{ProcessName=$ProcessName} }
        }
    }
    try {
        if (Get-NikioHostBlocker) { throw "Idle blocker false positive." }
        $script:FakeHostProcesses = @("obs64")
        if (Get-NikioHostBlocker) { throw "OBS must not block receiver publication." }
        Assert-NikioHostIdle
        $script:FakeHostProcesses = @("NikioCam","obs64")
        if ((Get-NikioHostBlocker) -ne "receiver-running") { throw "Receiver blocker not detected." }
        $Denied=$false
        try { Assert-NikioHostIdle } catch [System.OperationCanceledException] { $Denied=$true }
        if (-not $Denied) { throw "Host guard did not defer." }
        Write-Host "PASS: host blocker policy (no real process mutation)"
    } finally { Remove-Variable FakeHostProcesses -Scope Script -ErrorAction SilentlyContinue }
}
