# Only an explicitly approved local DEV camera installation. Never replaces Unity or OBS.
param([Parameter(Mandatory=$true)][string]$Candidate,[Parameter(Mandatory=$true)][ValidatePattern('^[a-f0-9]{64}$')][string]$ExpectedHash)
$ErrorActionPreference = "Stop"
$Id = "{9BE4E87A-64FC-4C32-AF43-7921723D8C61}"
$Class = "HKLM:\SOFTWARE\Classes\CLSID\$Id\InprocServer32"
$Category = "HKLM:\SOFTWARE\Classes\CLSID\{860BB310-5D01-11D0-BD3B-00A0C911CE86}\Instance\$Id"
$Prefix = Join-Path ([Environment]::GetFolderPath("ProgramFiles")) "NikioCamVirtualCamera-"
$Name = "NikioCamVirtualCamera.dll"
$Identity = [Security.Principal.WindowsIdentity]::GetCurrent()
if (-not [Environment]::Is64BitProcess -or -not ([Security.Principal.WindowsPrincipal]::new($Identity)).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) { exit 1 }

function Assert-Plain([string]$Path) {
    $Item = Get-Item -LiteralPath $Path -Force -ErrorAction Stop
    if ($Item.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw "Reparse path refused." }
    return $Item
}
function Test-OwnedDll([string]$Path,[string]$Hash) {
    if ($Path -cne ($Prefix + $Hash + "\" + $Name)) { return $false }
    try {
        $Dir = Assert-Plain (Split-Path -Parent $Path)
        $File = Assert-Plain $Path
        if (-not $Dir.PSIsContainer -or $File.PSIsContainer) { return $false }
        $Acl = Get-Acl -LiteralPath $Dir.FullName
        if ($Acl.AreAccessRulesProtected -or @($Acl.Access | Where-Object { -not $_.IsInherited }).Count) { return $false }
        $FileAcl = Get-Acl -LiteralPath $File.FullName
        if ($FileAcl.AreAccessRulesProtected -or @($FileAcl.Access | Where-Object { -not $_.IsInherited }).Count) { return $false }
        return ((Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant() -ceq $Hash)
    } catch { return $false }
}
function Invoke-Registration([string]$Path,[switch]$Remove) {
    $Args = '/s '
    if ($Remove) { $Args += '/u ' }
    $Args += '"' + $Path + '"'
    $p = Start-Process -FilePath (Join-Path $env:SystemRoot "System32\regsvr32.exe") -ArgumentList $Args -Wait -PassThru
    return $p.ExitCode
}
function Test-Registered([string]$Path) {
    try {
        $Server = (Get-Item -LiteralPath $Class).GetValue("")
        $Device = Get-ItemProperty -LiteralPath $Category
        return ($Server -ceq $Path -and $Device.FriendlyName -ceq "NikioCam")
    } catch { return $false }
}
try {
    if (Get-Process -Name NikioCam,CamDroid,obs64,obs32 -ErrorAction SilentlyContinue) { exit 75 }
    $InputFile = Assert-Plain $Candidate
    if ($InputFile.PSIsContainer -or $InputFile.Name -cne $Name -or $InputFile.Length -gt 16777216) { throw "Invalid candidate." }
    if ((Get-FileHash -LiteralPath $Candidate -Algorithm SHA256).Hash.ToLowerInvariant() -cne $ExpectedHash) { throw "Candidate hash mismatch." }
    $Old = $null
    if (Test-Path -LiteralPath $Class) {
        $Old = (Get-Item -LiteralPath $Class).GetValue("")
        $Match = [regex]::Match([string]$Old, '^' + [regex]::Escape($Prefix) + '([a-f0-9]{64})\\' + [regex]::Escape($Name) + '$')
        if (-not $Match.Success -or -not (Test-OwnedDll $Old $Match.Groups[1].Value)) { throw "Unknown existing NikioCam registration; preserved." }
    } elseif (Test-Path -LiteralPath $Category) { throw "Partial/unknown registration; preserved." }
    $Folder = $Prefix + $ExpectedHash
    $Destination = Join-Path $Folder $Name
    if (-not (Test-Path -LiteralPath $Folder)) {
        New-Item -ItemType Directory -Path $Folder -ErrorAction Stop | Out-Null
        $null = Assert-Plain $Folder
        [IO.File]::Copy($Candidate,$Destination,$false)
    }
    if (-not (Test-OwnedDll $Destination $ExpectedHash)) { throw "Protected camera copy not verified." }
    if (Test-Registered $Destination) { exit 0 }
    if ((Invoke-Registration $Destination) -ne 0 -or -not (Test-Registered $Destination)) {
        if ($Old) {
            if ((Invoke-Registration $Old) -ne 0 -or -not (Test-Registered $Old)) { throw "Previous camera registration requires recovery; DLLs preserved." }
        } else {
            $null = Invoke-Registration $Destination -Remove
        }
        throw "Camera registration failed; prior files preserved."
    }
    exit 0
} catch {
    Write-Host ("NikioCam camera registration: " + $_.Exception.Message)
    exit 1
}
