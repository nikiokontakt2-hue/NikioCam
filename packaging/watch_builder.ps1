param([switch]$Retry, [switch]$Once)
if ($Once) { try { [Console]::OutputEncoding = [Text.UTF8Encoding]::new($false) } catch {} }
$env:GIT_TERMINAL_PROMPT = "0"
$env:GCM_INTERACTIVE = "Never"
$ErrorActionPreference = "Stop"
$Repo = Split-Path -Parent $PSScriptRoot
. (Join-Path $PSScriptRoot "builder_remote.ps1")
. (Join-Path $PSScriptRoot "atomic_file.ps1")
. (Join-Path $PSScriptRoot "build_lock.ps1")
$Release = Join-Path $Repo "release"
New-Item -ItemType Directory -Force -Path $Release | Out-Null
$StatePath = Join-Path $Release "builder-state.json"
$RecoveryHold = Join-Path $Release "host-recovery.hold"
$Exe = Join-Path $Repo "windows\receiver\dist\NikioCam\NikioCam.exe"
$Builder = Join-Path $Repo "BUILDER-NikioCam.vbs"
try {
    $WatcherLock = [IO.File]::Open((Join-Path $Release "builder-watch.lock"), "OpenOrCreate", "ReadWrite", "None")
} catch {
    Write-Host "BUILDER NikioCam is already running in this checkout." -ForegroundColor Yellow
    exit 1
}

function Save-State([string]$Sha, [string]$Status, [int]$Code, [string]$Reason = "") {
    $Temp = "$StatePath.tmp"
    @{sha=$Sha; status=$Status; exit_code=$Code; reason=$Reason; utc=[DateTime]::UtcNow.ToString("o")} |
        ConvertTo-Json | Set-Content -Encoding UTF8 -LiteralPath $Temp
    Publish-NikioAtomicFile $Temp $StatePath
}

function Repair-Shortcuts {
    $Desktop = [Environment]::GetFolderPath("DesktopDirectory")
    if (-not $Desktop -or -not (Test-Path -LiteralPath $Desktop)) { return }
    $Shell = New-Object -ComObject WScript.Shell
    try {
        $Link = $Shell.CreateShortcut((Join-Path $Desktop "BUILDER (NikioCam).lnk"))
        $Link.TargetPath = Join-Path $env:SystemRoot "System32\wscript.exe"
        $Link.Arguments = '"' + $Builder + '"'
        $Link.WorkingDirectory = $Repo
        $Link.Description = "NikioCam local graphical builder"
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
    if (-not $Once) { Write-Host "Legacy console watcher | use BUILDER-NikioCam.vbs for GUI" }
    Write-Host "Support: https://tipply.pl/@nikio | https://nikio.pl"
    $WatcherHash = (Get-FileHash -LiteralPath $PSCommandPath -Algorithm SHA256).Hash
    if (-not $Once) { Write-Host "Retry failed SHA manually in the GUI." }
    $LastNotice = ""
    while ($true) {
        $CycleCode = 0
        try {
            try { Repair-Shortcuts } catch { Write-Warning "Shortcut repair failed: $($_.Exception.Message)" }
            $Branch = & git branch --show-current
            if ($LASTEXITCODE -ne 0 -or $Branch -ne "main") { throw "Checkout must be on main." }
            $Dirty = & git status --porcelain --untracked-files=no
            if ($LASTEXITCODE -ne 0 -or $Dirty) { throw "Tracked local changes; not overwriting." }
            $Sha = Get-NikioRemoteHead $Repo
            Write-Host "NIKIO_TARGET $Sha"
            $State = $null
            if (Test-Path -LiteralPath $StatePath) {
                $State = Get-Content -Raw -LiteralPath $StatePath | ConvertFrom-Json
            }
            if ($State -and $State.sha -eq $Sha -and $State.status -eq "success") {
                try {
                    if (-not (Test-Path -LiteralPath $Exe)) { throw "DEV EXE missing." }
                    $Version = [regex]::Match((Get-Content -Raw -LiteralPath (Join-Path $Repo "app\build.gradle")), "versionName\s+\x27([0-9.]+-nikio)\x27")
                    if (-not $Version.Success) { throw "DEV version missing." }
                    & (Join-Path $Repo "windows\receiver\.venv\Scripts\python.exe") (Join-Path $PSScriptRoot "dev_completion.py") verify $Repo $Sha $Version.Groups[1].Value
                    if ($LASTEXITCODE -ne 0) { throw "DEV completion missing." }
                } catch {
                    # Existing success is no longer usable. One normal repair attempt,
                    # then preserve the existing no-repeat policy for a failed SHA.
                    Write-Warning "Previously successful DEV is incomplete; repair required."
                    $State = $null
                }
            }
            if ((Test-Path -LiteralPath $RecoveryHold) -and -not $Retry) {
                $CycleCode = 75
                $Notice = "Receiver recovery hold; use manual Retry to resume builds."
            } elseif ($State -and $State.sha -eq $Sha -and $State.status -ne "deferred" -and -not $Retry) {
                $Notice = "Waiting for new commit: $($Sha.Substring(0,12)) ($($State.status))"
            } elseif ($Blocker = Get-NikioHostBlocker) {
                $CycleCode = 75
                Save-State $Sha "deferred" 75 $Blocker
                $Notice = "DEV deferred before compilation: $Blocker. Not interrupting."
            } else {
                $BuildArgs = @("-ExpectedHead", $Sha)
                if ($Retry -and (Test-Path -LiteralPath $RecoveryHold)) { $BuildArgs += "-ResumeHost" }
                Save-State $Sha "attempting" -1
                $Retry = $false
                Write-Host "Building $Sha" -ForegroundColor Cyan
                & powershell -NoProfile -NonInteractive -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot "build_all.ps1") @BuildArgs
                $Code = $LASTEXITCODE
                if ($Code -eq 0) {
                    try {
                        $Version = [regex]::Match((Get-Content -Raw -LiteralPath (Join-Path $Repo "app\build.gradle")), "versionName\s+\x27([0-9.]+-nikio)\x27")
                        if (-not $Version.Success) { throw "DEV version missing." }
                        & (Join-Path $Repo "windows\receiver\.venv\Scripts\python.exe") (Join-Path $PSScriptRoot "dev_completion.py") verify $Repo $Sha $Version.Groups[1].Value
                        if ($LASTEXITCODE -ne 0) { throw "DEV completion missing." }
                    } catch { $Code = 1; Write-Warning "Mandatory DEV completion missing; no success or AUTO." }
                }
                $CycleCode = $Code
                if ($Code -eq 75) {
                    $Blocker = Get-NikioHostBlocker
                    if (-not $Blocker) { $Blocker = "publication-deferred" }
                    Save-State $Sha "deferred" $Code $Blocker
                    $Notice = "Build deferred; waiting for idle."
                } elseif ($Code -eq 0) {
                    Save-State $Sha "success" 0
                    try { Repair-Shortcuts } catch { Write-Warning "Shortcut repair failed: $($_.Exception.Message)" }
                    $Notice = "Build OK; waiting for a new commit."
                } else {
                    Save-State $Sha "failed" $Code
                    $Notice = "Build failed ($Code); see release\build-*.log. Waiting for a NEW SHA."
                    Write-Host $Notice -ForegroundColor Red
                    $LastNotice = $Notice
                }
            }
            if ($Notice -ne $LastNotice) {
                Write-Host $Notice
                $LastNotice = $Notice
            }
        } catch {
            $CycleCode = 1
            $Notice = $_.Exception.Message
            if ($Notice -ne $LastNotice) {
                Write-Host $Notice -ForegroundColor Yellow
                $LastNotice = $Notice
            }
        }
        # Prepare the system device in the verified DEV cycle, independently of
        # WPF reloads and of any running receiver/capture client. Camera failure
        # is NOT a reason to rebuild a successful DEV.
        try {
            if ($CycleCode -eq 0 -and -not (Test-Path -LiteralPath $RecoveryHold) -and
                -not (Test-Path -LiteralPath (Join-Path $Release "camera-auto.disabled"))) {
                $LocalHead = & git rev-parse HEAD
                if ($LASTEXITCODE -eq 0 -and $LocalHead -ceq $Sha -and $Sha -cmatch '^[0-9a-f]{40}$') {
                    . (Join-Path $PSScriptRoot "builder_ui_policy.ps1")
                    $Receipt = Get-Content -Raw -LiteralPath (Join-Path $Release "last-success-DEV.json") | ConvertFrom-Json
                    if ($Receipt.manifest -cmatch '^build-\d{8}-\d{6}-\d{3}\.json$') {
                        $Manifest = Get-Content -Raw -LiteralPath (Join-Path $Release $Receipt.manifest) | ConvertFrom-Json
                        $Camera = $null
                        $CameraState = Join-Path $Release "camera-setup.json"
                        if (Test-Path -LiteralPath $CameraState) {
                            $Camera = Get-Content -Raw -LiteralPath $CameraState | ConvertFrom-Json
                            if (-not $Camera) { throw "Invalid camera setup state." }
                        }
                        if (Get-NikioCameraEligibility $Receipt $Manifest $Camera $Sha $true (Test-NikioCameraRegistration $Camera)) {
                            Write-Host "NIKIO_CAMERA_AUTO $Sha"
                            & powershell -NoProfile -NonInteractive -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot "build_virtual_camera.ps1") -ExpectedHead $Sha -Install
                            Write-Host "NIKIO_CAMERA_EXIT $LASTEXITCODE"
                        }
                    }
                }
            }
        } catch { Write-Warning "Independent camera preparation unavailable; DEV preserved." }
        # Independent component deployments, only after the current successful DEV.
        try {
            if ($CycleCode -eq 0 -and -not (Test-Path -LiteralPath $RecoveryHold)) {
                $current = Get-Content -Raw -LiteralPath $StatePath | ConvertFrom-Json
                $localHead = & git rev-parse HEAD
                if ($LASTEXITCODE -eq 0 -and $current.status -eq "success" -and $current.sha -eq $Sha -and $localHead -eq $Sha) {
                    foreach ($component in @("android")) {
                        if (Test-Path -LiteralPath (Join-Path $Release ($component + "-auto.enabled"))) {
                            & powershell -NoProfile -NonInteractive -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot "deploy_component.ps1") -Component $component -Automatic
                            Write-Host "$component deployment exit: $LASTEXITCODE"
                        }
                    }
                }
            }
        } catch { Write-Warning "Component deployment unavailable; DEV preserved." }
        # Reload reporting helper after a source update; never wait for network delivery.
        try {
            $reportHelper = Join-Path $PSScriptRoot "builder_report.ps1"
            if (Test-Path -LiteralPath $reportHelper) { . $reportHelper; Start-NikioReportWorker $Repo }
        } catch { Write-Warning "Raportowanie niedostepne." }
        if ($Once) { exit $CycleCode }
        # Restart this script only after the next source update changed the watcher itself.
        # The outer launcher handles the restart, avoiding a second lock owner.
        if ((Get-FileHash -LiteralPath $PSCommandPath -Algorithm SHA256).Hash -ne $WatcherHash) { exit 76 }
        Start-Sleep -Seconds 30
    }
} finally {
    Pop-Location
    $WatcherLock.Dispose()
}
