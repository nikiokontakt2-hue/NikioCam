# Shared checkout lock. Nested builds pass the live parent FileStream.
function Enter-NikioBuildLock([string]$Repo, [System.IO.FileStream]$Existing = $null) {
    $Dir = Join-Path $Repo "release"
    New-Item -ItemType Directory -Force -Path $Dir | Out-Null
    $Path = [IO.Path]::GetFullPath((Join-Path $Dir "build-all.lock"))
    if ($null -ne $Existing) {
        if (-not $Existing.CanWrite -or $Existing.Name -ne $Path) {
            throw "Invalid inherited build lock."
        }
        return @{ Stream = $Existing; Owned = $false }
    }
    $Stream = [IO.File]::Open($Path, "OpenOrCreate", "ReadWrite", "None")
    return @{ Stream = $Stream; Owned = $true }
}

function Exit-NikioBuildLock($Lease) {
    if ($Lease -and $Lease.Owned) { $Lease.Stream.Dispose() }
}

function Assert-NikioReceiverIdle {
    if (Get-Process -Name NikioCam,CamDroid -ErrorAction SilentlyContinue) {
        throw [System.OperationCanceledException]::new("NikioCam is running. Close it before replacing the receiver; no process was stopped.")
    }
}

# Receiver publication deliberately shares the OBS process guard. Apply it
# before expensive work as well as immediately before mutating runtime files.
function Get-NikioHostBlocker {
    if (Get-Process -Name NikioCam,CamDroid -ErrorAction SilentlyContinue) { return "receiver-running" }
    if (Get-Process -Name obs64,obs32,obs -ErrorAction SilentlyContinue) { return "obs-running" }
    return ""
}
function Assert-NikioHostIdle {
    $Blocker = Get-NikioHostBlocker
    if ($Blocker) { throw [System.OperationCanceledException]::new("DEV deferred: $Blocker. No process was stopped.") }
}
