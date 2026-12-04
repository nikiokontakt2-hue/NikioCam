# Explicit signed OBS migration from the current local production ZIP.
param([Parameter(Mandatory=$true)][string]$Archive, [Parameter(Mandatory=$true)][string]$ExpectedHead)
$ErrorActionPreference = "Stop"
$Repo = Split-Path -Parent $PSScriptRoot
. (Join-Path $PSScriptRoot "build_lock.ps1")
. (Join-Path $PSScriptRoot "release_profile.ps1")
Clear-NikioSigningSecrets
try { $Lease = Enter-NikioBuildLock $Repo } catch [System.IO.IOException] { exit 75 }
$Stage = ""
try {
    if (Get-Process -Name NikioCam,CamDroid,obs64,obs32,obs -ErrorAction SilentlyContinue) { exit 75 }
    if (Test-Path -LiteralPath (Join-Path $Repo "release\obs-auto.enabled")) { throw "Disable DEV OBS AUTO before signed deployment." }
    $Head = & git -C $Repo rev-parse HEAD
    if ($LASTEXITCODE -ne 0 -or $Head -cnotmatch '^[0-9a-f]{40}$' -or $Head -cne $ExpectedHead) { throw "Invalid source HEAD." }
    $Dirty = & git -C $Repo status --porcelain --untracked-files=no
    if ($LASTEXITCODE -ne 0 -or $Dirty) { throw "Clean checkout required." }
    $Match = [regex]::Match((Get-Content -Raw -LiteralPath (Join-Path $Repo "app\build.gradle")), "versionName\s+\x27([0-9.]+-nikio)\x27")
    if (-not $Match.Success) { throw "Invalid version." }
    $Version = $Match.Groups[1].Value
    Import-NikioReleaseProfile $Repo "Obs"
    $Python = Join-Path $Repo "windows\receiver\.venv\Scripts\python.exe"
    if (-not (Test-Path -LiteralPath $Python -PathType Leaf)) { throw "Complete DEV first." }
    & $Python (Join-Path $PSScriptRoot "dev_completion.py") verify $Repo $Head $Version
    if ($LASTEXITCODE -ne 0) { throw "Current DEV completion required." }
    $File = Get-Item -LiteralPath $Archive
    $Parent = [IO.Path]::GetFullPath((Join-Path $Repo "release\production"))
    if ($File.PSIsContainer -or ($File.Attributes -band [IO.FileAttributes]::ReparsePoint) -or
        $File.Name -cne "NikioCam-SIGNED-CANDIDATE.zip" -or
        $File.Directory.Parent.FullName -ine $Parent -or
        $File.Directory.Name -notlike ("distribution-" + $Head.Substring(0,12) + "-*")) { throw "Select a current locally built signed candidate." }
    foreach ($Dir in @($File.Directory,$File.Directory.Parent)) {
        if ($Dir.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw "Unexpected archive directory." }
    }
    $Checksum = Join-Path $File.Directory.FullName "SHA256.txt"
    $Sidecar = Get-Item -LiteralPath $Checksum
    if ($Sidecar.PSIsContainer -or $Sidecar.Length -gt 256 -or ($Sidecar.Attributes -band [IO.FileAttributes]::ReparsePoint)) { throw "Invalid local checksum." }
    $Hash = (Get-FileHash -LiteralPath $File.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
    if ((Get-Content -Raw -LiteralPath $Checksum).Trim() -cne ($Hash + "  " + $File.Name)) { throw "Local archive checksum mismatch." }
    $Stage = Join-Path $Repo ("release\obs-signed-" + [Guid]::NewGuid().ToString("N"))
    New-Item -ItemType Directory -Path $Stage | Out-Null
    $Locale = Join-Path $Repo "obs-plugin\data\locale\en-US.ini"
    $PowerShell = Join-Path $PSHOME "powershell.exe"
    $Target = Join-Path $env:ProgramData "obs-studio"
    # The Python transaction independently checks process state, publisher pin,
    # package identity, source bytes and the shared OBS deployment lock.
    & $Python (Join-Path $PSScriptRoot "signed_obs_package.py") $File.FullName $Stage $Locale $Head $Version $PowerShell --install-root $Target --archive-sha256 $Hash --migrate-legacy
    exit $LASTEXITCODE
} catch {
    Write-Host "Signed OBS deployment failed. $($_.Exception.Message)"
    exit 1
} finally {
    if ($Stage -and (Test-Path -LiteralPath $Stage)) { Remove-Item -LiteralPath $Stage -Recurse -Force -ErrorAction SilentlyContinue }
    Exit-NikioBuildLock $Lease
}
