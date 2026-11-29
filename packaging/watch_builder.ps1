param([switch]$Retry)
$ErrorActionPreference = "Stop"
$Repo = Split-Path -Parent $PSScriptRoot
$Release = Join-Path $Repo "release"
New-Item -ItemType Directory -Force -Path $Release | Out-Null
$StatePath = Join-Path $Release "builder-state.json"
$Exe = Join-Path $Repo "windows\receiver\dist\NikioCam\NikioCam.exe"
$Builder = Join-Path $Repo "BUILDER-NikioCam.bat"
try {
    $WatcherLock = [IO.File]::Open((Join-Path $Release "builder-watch.lock"), "OpenOrCreate", "ReadWrite", "None")
} catch {
    Write-Host "BUILDER NikioCam is already running in this checkout." -ForegroundColor Yellow
    exit 1
}

function Save-State([string]$Sha, [string]$Status, [int]$Code) {
    $Temp = "$StatePath.tmp"
    @{sha=$Sha; status=$Status; exit_code=$Code; utc=[DateTime]::UtcNow.ToString("o")} |
        ConvertTo-Json | Set-Content -Encoding UTF8 -LiteralPath $Temp
    if (Test-Path -LiteralPath $StatePath) {
        [IO.File]::Replace($Temp, $StatePath, $null)
    } else {
        [IO.File]::Move($Temp, $StatePath)
    }
}

function Repair-Shortcuts {
    $Desktop = [Environment]::GetFolderPath("DesktopDirectory")
    if (-not $Desktop -or -not (Test-Path -LiteralPath $Desktop)) { return }
    $Shell = New-Object -ComObject WScript.Shell
    try {
        $Link = $Shell.CreateShortcut((Join-Path $Desktop "BUILDER (NikioCam).lnk"))
        $Link.TargetPath = $Builder
        $Link.WorkingDirectory = $Repo
        $Link.Description = "NikioCam local continuous builder"
        $Link.Save()
        if (Test-Path -LiteralPath $Exe) {
            $Link = $Shell.CreateShortcut((Join-Path $Desktop "NikioCam.lnk"))
            $Link.TargetPath = $Exe
            $Link.WorkingDirectory = (Split-Path -Parent $Exe)
            $Link.IconLocation = "$Exe,0"
            $Link.Save()
        }
    } finally {
        [void][Runtime.InteropServices.Marshal]::ReleaseComObject($Shell)
    }
}

Push-Location $Repo
try {
    Write-Host "BUILDER (NikioCam) | checks every 30 seconds | Ctrl+C to stop"
    Write-Host "Support: https://tipply.pl/@nikio | https://nikio.pl"
    $WatcherHash = (Get-FileHash -LiteralPath $PSCommandPath -Algorithm SHA256).Hash
    Write-Host "Retry failed SHA manually: BUILDER-NikioCam.bat -Retry (close this builder first)"
    $LastNotice = ""
    while ($true) {
        try {
            try { Repair-Shortcuts } catch { Write-Warning "Shortcut repair failed: $($_.Exception.Message)" }
            $Branch = & git branch --show-current
            if ($LASTEXITCODE -ne 0 -or $Branch -ne "main") { throw "Checkout must be on main." }
            $Dirty = & git status --porcelain --untracked-files=no
            if ($LASTEXITCODE -ne 0 -or $Dirty) { throw "Tracked local changes; not overwriting." }
            $Remote = & git ls-remote --exit-code origin refs/heads/main
            if ($LASTEXITCODE -ne 0 -or -not $Remote) { throw "Cannot check origin/main." }
            $Sha = ($Remote -split "\s+")[0]
            if ($Sha -notmatch '^[0-9a-f]{40}$') { throw "Invalid remote SHA." }
            $State = $null
            if (Test-Path -LiteralPath $StatePath) {
                $State = Get-Content -Raw -LiteralPath $StatePath | ConvertFrom-Json
            }
            if ($State -and $State.sha -eq $Sha -and $State.status -eq "success" -and -not (Test-Path -LiteralPath $Exe)) {
                $State = $null
            }
            if ($State -and $State.sha -eq $Sha -and -not $Retry) {
                $Notice = "Waiting for new commit: $($Sha.Substring(0,12)) ($($State.status))"
            } elseif (Get-Process -Name NikioCam,CamDroid -ErrorAction SilentlyContinue) {
                $Notice = "Update available; close NikioCam when finished streaming. Not interrupting."
            } else {
                Save-State $Sha "attempting" -1
                $Retry = $false
                Write-Host "Building $Sha" -ForegroundColor Cyan
                & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot "build_all.ps1") -ExpectedHead $Sha
                $Code = $LASTEXITCODE
                if ($Code -eq 75) {
                    Save-State "" "deferred" $Code
                    $Notice = "Build deferred; waiting for idle."
                } elseif ($Code -eq 0) {
                    Save-State $Sha "success" 0
                    try { Repair-Shortcuts } catch { Write-Warning "Shortcut repair failed: $($_.Exception.Message)" }
                    $Notice = "Build OK; waiting for a new commit."
                } else {
                    Save-State $Sha "failed" $Code
                    $Notice = "Build failed ($Code); see release\build-*.log. Waiting for a NEW SHA."
                    Write-Host $Notice -ForegroundColor Red
                }
            }
            if ($Notice -ne $LastNotice) {
                Write-Host $Notice
                $LastNotice = $Notice
            }
        } catch {
            $Notice = $_.Exception.Message
            if ($Notice -ne $LastNotice) {
                Write-Host $Notice -ForegroundColor Yellow
                $LastNotice = $Notice
            }
        }
        # Restart this script only after the next source update changed the watcher itself.
        # The outer launcher handles the restart, avoiding a second lock owner.
        if ((Get-FileHash -LiteralPath $PSCommandPath -Algorithm SHA256).Hash -ne $WatcherHash) { exit 76 }
        Start-Sleep -Seconds 30
    }
} finally {
    Pop-Location
    $WatcherLock.Dispose()
}
