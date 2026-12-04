# Explicit read-only installed RELEASE audit. Never executes setup or uninstaller.
param([Parameter(Mandatory=$true)][string]$Archive)
$ErrorActionPreference = "Stop"
$Repo = Split-Path -Parent $PSScriptRoot
. (Join-Path $PSScriptRoot "build_lock.ps1")
. (Join-Path $PSScriptRoot "builder_report.ps1")
. (Join-Path $PSScriptRoot "release_profile.ps1")
Clear-NikioSigningSecrets
try { $Lease = Enter-NikioBuildLock $Repo } catch [System.IO.IOException] { exit 75 }
$Sha = ""; $Version = ""; $Clock = [Diagnostics.Stopwatch]::StartNew()
try {
    if (Get-Process -Name NikioCam,CamDroid,obs64,obs32,obs -ErrorAction SilentlyContinue) { exit 75 }
    $Head = & git -C $Repo rev-parse HEAD
    if ($LASTEXITCODE -ne 0 -or $Head -cnotmatch '^[0-9a-f]{40}$') { throw "Invalid source HEAD." }
    $Dirty = & git -C $Repo status --porcelain --untracked-files=no
    if ($LASTEXITCODE -ne 0 -or $Dirty) { throw "Clean checkout required." }
    $Match = [regex]::Match((Get-Content -Raw -LiteralPath (Join-Path $Repo "app\build.gradle")), "versionName\s+\x27([0-9.]+-nikio)\x27")
    if (-not $Match.Success) { throw "Invalid version." }
    $Sha = $Head; $Version = $Match.Groups[1].Value
    $File = Get-Item -LiteralPath $Archive
    $Parent = [IO.Path]::GetFullPath((Join-Path $Repo "release\production"))
    if ($File.PSIsContainer -or ($File.Attributes -band [IO.FileAttributes]::ReparsePoint) -or
        $File.Name -cne "NikioCam-SIGNED-CANDIDATE.zip" -or
        $File.Directory.Parent.FullName -ine $Parent -or
        $File.Directory.Name -notlike ("distribution-" + $Sha.Substring(0,12) + "-*")) { throw "Select a current locally built signed candidate." }
    $Checksum = Join-Path $File.Directory.FullName "SHA256.txt"
    $Sidecar = Get-Item -LiteralPath $Checksum
    if ($Sidecar.PSIsContainer -or $Sidecar.Length -gt 256 -or ($Sidecar.Attributes -band [IO.FileAttributes]::ReparsePoint)) { throw "Invalid local checksum." }
    $Expected = (Get-Content -Raw -LiteralPath $Checksum).Trim()
    $Hash = (Get-FileHash -LiteralPath $File.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($Expected -cne ($Hash + "  " + $File.Name)) { throw "Local archive checksum mismatch." }
    $ShortVersion = $Version.Replace("-nikio","")
    # Match the fixed versioned installation registration; never use its command strings.
    $Registry = [Microsoft.Win32.RegistryKey]::OpenBaseKey([Microsoft.Win32.RegistryHive]::LocalMachine,[Microsoft.Win32.RegistryView]::Registry64)
    try {
        $Key = $Registry.OpenSubKey("Software\Microsoft\Windows\CurrentVersion\Uninstall\NikioCam-release-" + $ShortVersion + "_is1")
        if (-not $Key) { throw "Install the signed candidate and its OBS component first." }
        try {
            $Location = $Key.GetValue("InstallLocation")
            if (-not $Location) { $Location = $Key.GetValue("Inno Setup: App Path") }
            if (-not $Location -or $Key.GetValue("DisplayVersion") -ne $ShortVersion) { throw "Installed release identity mismatch." }
        } finally { $Key.Dispose() }
    } finally { $Registry.Dispose() }
    $Installed = [IO.Path]::GetFullPath([string]$Location).TrimEnd('\')
    $ExpectedInstalled = [IO.Path]::GetFullPath((Join-Path $env:ProgramW6432 ("NikioCam-release-" + $ShortVersion))).TrimEnd('\')
    if ($Installed -ine $ExpectedInstalled) { throw "Unexpected installed release location." }
    $Plugin = Join-Path $env:ProgramData "obs-studio\plugins\camdroid-audio\bin\64bit\camdroid-audio.dll"
    Import-NikioReleaseProfile $Repo "Verify"
    $Python = Join-Path $Repo "windows\receiver\.venv\Scripts\python.exe"
    $PowerShell = Join-Path $PSHOME "powershell.exe"
    foreach ($Tool in @($Python,$PowerShell,$env:NIKIO_RELEASE_JAVA,$env:NIKIO_RELEASE_APKSIGNER_JAR)) {
        if (-not $Tool -or -not (Test-Path -LiteralPath $Tool -PathType Leaf)) { throw "Local audit tool missing." }
    }
    $Output = & $Python (Join-Path $PSScriptRoot "installed_release_audit.py") $File.FullName $Installed $Plugin $Sha $Version $env:NIKIO_RELEASE_JAVA $env:NIKIO_RELEASE_APKSIGNER_JAR $PowerShell
    if ($LASTEXITCODE -ne 0) { throw "Installed RELEASE verification failed; check APK, host, OBS plugin and uninstaller." }
    $Result = $Output | ConvertFrom-Json
    if ($Result.sha -cne $Sha -or $Result.version -cne $Version -or $Result.status -cne "installed_files_verified" -or $Result.device_test -cne "pending") { throw "Invalid audit result." }
    if ((Get-FileHash -LiteralPath $File.FullName -Algorithm SHA256).Hash.ToLowerInvariant() -cne $Hash) { throw "Archive changed during audit." }
    $Now = & git -C $Repo rev-parse HEAD
    if ($LASTEXITCODE -ne 0 -or $Now -cne $Sha) { throw "HEAD changed." }
    Write-NikioReportFile (Join-Path $Repo "release\installed-release-audit.json") ($Result | ConvertTo-Json -Compress)
    Save-NikioReport $Repo "RELEASE" $Sha $Version "distribution" "incomplete" 0 "" "installed-audit" $Clock.ElapsedMilliseconds
    Write-Host "Installed files and signatures verified; device tests, actual uninstall and runtime acceptance pending."
    exit 0
} catch {
    if ($Sha) { Save-NikioReport $Repo "RELEASE" $Sha $Version "distribution" "failed" 1 "" "installed-audit" $Clock.ElapsedMilliseconds }
    Write-Host "Installed RELEASE audit failed. $($_.Exception.Message)"
    exit 1
} finally {
    Exit-NikioBuildLock $Lease
    Start-NikioReportWorker $Repo
}
