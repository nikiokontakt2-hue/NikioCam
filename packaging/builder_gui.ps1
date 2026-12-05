param([switch]$Retry)
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName PresentationFramework,PresentationCore,WindowsBase
Add-Type -AssemblyName System.Windows.Forms
. (Join-Path $PSScriptRoot "builder_ui_policy.ps1")
. (Join-Path $PSScriptRoot "gradle_capture.ps1")
. (Join-Path $PSScriptRoot "android_sdk.ps1")
$Repo = Split-Path -Parent $PSScriptRoot
$Release = Join-Path $Repo "release"
$WorkerPath = Join-Path $PSScriptRoot "watch_builder.ps1"
$PolicyPath = Join-Path $PSScriptRoot "builder_ui_policy.ps1"
$LayoutPath = Join-Path $PSScriptRoot "builder_ui.xaml"
$Exe = Join-Path $Repo "windows\receiver\dist\NikioCam\NikioCam.exe"
$StatePath = Join-Path $Release "builder-state.json"
$AutoPath = Join-Path $Release "release-auto.json"
$AutoConsent = Join-Path $Release "release-auto.enabled"
$PowerShell = Join-Path $PSHOME "powershell.exe"
New-Item -ItemType Directory -Force -Path $Release | Out-Null
try { $GuiLock = [IO.File]::Open((Join-Path $Release "builder-gui.lock"),"OpenOrCreate","ReadWrite","None") }
catch { [void][Windows.MessageBox]::Show("Builder jest juz uruchomiony w tym katalogu.","NikioCam"); exit 2 }
$script:Clock = [Diagnostics.Stopwatch]::StartNew()
$script:Deadline = 0.0
$script:ReportDeadline = 0.0
$script:Worker = $null
$script:WorkerMode = "DEV"
$script:Enabled = $true
$script:RetryNext = [bool]$Retry
$script:Closing = $false
$script:ReloadPending = $false
$script:ExitCode = 0
$script:GuiPath = $PSCommandPath
$script:UiHashes = @{}
foreach ($Path in @($script:GuiPath,$PolicyPath,$LayoutPath)) { $script:UiHashes[$Path] = (Get-FileHash -LiteralPath $Path).Hash }
$script:TargetSha = ""
$script:TargetVersion = ""
$script:LastCheck = ""
$script:StageSeen = $false
$script:LogView = "DEV"
$script:LogBuffers = @{DEV="";AUTO="";RELEASE="";COMPONENTS=""}
$script:LogPrefix = ""
$script:LastOutputKey = ""
$script:JsonCache = @{}
$script:ExeKey = ""
$script:ExeVersion = "-"
$script:Started = $false
$script:LastDevCode = -1
$script:ReportPending = 0
$script:QueueNext = 0.0
$script:StdOut = ""
$script:StdErr = ""
$fg = "#EEF2FA"; $muted = "#9AAAC0"; $accent = "#A78BFA"; $good = "#67D99E"; $warn = "#F0C778"; $bad = "#FFAAAA"
$script:Brushes = @{}
foreach ($Color in @($fg,$muted,$accent,$good,$warn,$bad)) { $script:Brushes[$Color] = [Windows.Media.BrushConverter]::new().ConvertFromString($Color) }
function Set-Label($Label,[string]$Text,[string]$Color) {
    if ($Label.Text -cne $Text) { $Label.Text = $Text }
    $Label.Foreground = $script:Brushes[$Color]
}
function Read-State([string]$Path) {
    try {
        $Info = Get-Item -LiteralPath $Path -ErrorAction Stop
        if ($Info.Length -gt 8388608) { throw "oversized state" }
        $Key = "$($Info.LastWriteTimeUtc.Ticks)|$($Info.Length)"
        $Cached = $script:JsonCache[$Path]
        if ($Cached -and $Cached.key -ceq $Key) { return $Cached.value }
        $Value = Get-Content -Raw -LiteralPath $Path -Encoding UTF8 | ConvertFrom-Json
        $script:JsonCache[$Path] = @{key=$Key;value=$Value}
        return $Value
    } catch { $script:JsonCache.Remove($Path) }
}
function Short-Sha([string]$Sha) {
    if ($Sha -cmatch '^[0-9a-f]{40}$') { return $Sha.Substring(0,12) }
    return "-"
}
function Read-Tail([string]$Path) {
    if (-not $Path -or -not (Test-Path -LiteralPath $Path)) { return "" }
    $Stream = $null; $Reader = $null
    try {
        $Stream = [IO.File]::Open($Path,"Open","Read",([IO.FileShare]::ReadWrite -bor [IO.FileShare]::Delete))
        [void]$Stream.Seek([Math]::Max(0,$Stream.Length-49152),[IO.SeekOrigin]::Begin)
        $Reader = [IO.StreamReader]::new($Stream,[Text.Encoding]::UTF8,$true,4096,$false)
        $Buffer = New-Object char[] 49152
        $Length = $Reader.ReadBlock($Buffer,0,$Buffer.Length)
        return [string]::new($Buffer,0,$Length)
    } catch [IO.IOException] { return "" }
    finally { if ($Reader) { $Reader.Dispose() } elseif ($Stream) { $Stream.Dispose() } }
}
function Get-LogPath([string]$Group,[string]$Kind) { Join-Path $Release ("gui-" + $Group + "." + $Kind + ".log") }
function Render-Log {
    $Value = [string]$script:LogBuffers[$script:LogView]
    if (-not $Value) { $Value = "Brak logow " + $script:LogView + ". Pelne transkrypcje w folderze release." }
    if ($Log.Text -cne $Value) {
        $Follow = ($Log.ExtentHeight - $Log.ViewportHeight - $Log.VerticalOffset) -le 8
        $Offset = $Log.VerticalOffset
        $Log.Text = $Value
        if ($Follow) { $Log.ScrollToEnd() } else { $Log.ScrollToVerticalOffset($Offset) }
    }
}
function Select-Log([string]$Group) {
    $script:LogView = $Group
    switch ($Group) {
        "DEV" { $DevLogBtn.IsChecked = $true }
        "AUTO" { $AutoLogBtn.IsChecked = $true }
        "RELEASE" { $ReleaseLogBtn.IsChecked = $true }
        default { $ComponentLogBtn.IsChecked = $true }
    }
    Render-Log
}
function Refresh-Log([switch]$Force) {
    if (-not $script:Worker) { return }
    if ($script:WorkerMode -eq "SDK") {
        $Output = Read-Tail (Join-Path $Release "sdk-setup.log")
        if ($Output) { $script:LogBuffers["COMPONENTS"] = Limit-NikioLog $Output 48000; if ($script:LogView -eq "COMPONENTS") { Render-Log } }
        return
    }
    $Parts = foreach ($Path in @($script:StdOut,$script:StdErr)) {
        $Item = Get-Item -LiteralPath $Path -ErrorAction SilentlyContinue
        if ($Item) { "$($Item.Length):$($Item.LastWriteTimeUtc.Ticks)" } else { "-" }
    }
    $Key = $Parts -join "|"
    if (-not $Force -and $Key -ceq $script:LastOutputKey) { return }
    $script:LastOutputKey = $Key
    $Output = Read-Tail $script:StdOut
    $Errors = Read-Tail $script:StdErr
    $Group = Get-NikioLogGroup $script:WorkerMode
    # Keep actual stderr visible at the end of the bounded preview.
    $ErrorTail = Limit-NikioLog $Errors 12000
    $OutputTail = Limit-NikioLog ($script:LogPrefix + $Output) 35000
    $script:LogBuffers[$Group] = $OutputTail + [Environment]::NewLine + $ErrorTail
    if ($script:WorkerMode -eq "DEV") {
        $Target = [regex]::Matches($Output,'NIKIO_TARGET ([a-f0-9]{40})')
        if ($Target.Count) {
            $NewSha = $Target[$Target.Count-1].Groups[1].Value
            if ($script:TargetSha -cne $NewSha) { $script:TargetVersion = "" }
            $script:TargetSha = $NewSha
        }
        $Version = [regex]::Matches($Output,'NIKIO_VERSION ([0-9.]+-nikio)')
        if ($Version.Count) { $script:TargetVersion = $Version[$Version.Count-1].Groups[1].Value }
    }
    $Stage = Get-NikioStage $Output $script:WorkerMode
    if ($Stage) {
        $script:StageSeen = $true
        $Text = "Etap $($Stage.number)/$($Stage.total) - $($Stage.name)"
        if ($script:WorkerMode -eq "DEV") {
            Set-Label $RunValue "KOMPILOWANIE" $accent
            Set-Label $StageValue $Text $muted
            $Progress.IsIndeterminate = $false; $Progress.Value = $Stage.number - 1
        } else {
            Set-Label $ReleaseStage $Text $muted
            $ReleaseProgress.IsIndeterminate = $false; $ReleaseProgress.Value = $Stage.number - 1
        }
    }
    if ($script:LogView -eq $Group) { Render-Log }
}
function Invoke-ReporterTick {
    if ($script:Closing -or $script:Clock.Elapsed.TotalSeconds -lt $script:ReportDeadline) { return }
    $script:ReportDeadline = $script:Clock.Elapsed.TotalSeconds + 60
    try { . (Join-Path $PSScriptRoot "builder_report.ps1"); Start-NikioReportWorker $Repo } catch {}
}
function Refresh-ReportState {
    $On = -not (Test-Path -LiteralPath (Join-Path $Release "reports-disabled"))
    $ReportButton.IsChecked = $On
    if (-not $On) { Set-Label $ReportValue "Wylaczone" $muted; return }
    if ($script:Clock.Elapsed.TotalSeconds -ge $script:QueueNext) {
        $script:QueueNext = $script:Clock.Elapsed.TotalSeconds + 5
        $Count = 0
        foreach ($Mode in @("DEV","RELEASE")) { $Count += @(Get-ChildItem -LiteralPath (Join-Path $Release ("report-queue-" + $Mode)) -Filter "*.json" -File -ErrorAction SilentlyContinue).Count }
        $script:ReportPending = $Count
    }
    $Status = ""
    try { $Status = (Get-Content -Raw -LiteralPath (Join-Path $Release "report-status.txt") -ErrorAction Stop).Trim() } catch {}
    $Color = $warn
    $Text = switch ($Status) {
        "up_to_date" { $Color=$good; "Raporty aktualne" }
        "no_reports" { "Brak raportow" }
        "pending" { "Kolejka raportow" }
        "auth_required" { "Brak dostepu z zapisanych poswiadczen GitHub" }
        "rate_limited" { "Limit GitHub - kolejka zachowana" }
        "destination_unavailable" { "Brak repo / dostepu" }
        "private_required" { "Wymagane private" }
        "issues_required" { "Wlacz Issues" }
        "network_error" { "Offline" }
        "python_missing" { "Brak Python" }
        "reporter_launch_failed" { $Color=$bad; "Blad startu reportera" }
        "report_error" { $Color=$bad; "Blad raportu" }
        "reporter_issue_missing" { "Brak Issue REPORTER" }
        "issue_lookup_limit" { "Limit Issues" }
        "duplicate_issue" { "Duplikat Issues" }
        default { "Oczekiwanie na reporter" }
    }
    Set-Label $ReportValue ("$Text | Oczekujace: " + $script:ReportPending) $Color
}
function Refresh-ComponentState {
    foreach ($item in @(@{name="android";label=$AndroidValue;button=$AutoAndroidButton},@{name="obs";label=$ObsValue;button=$AutoObsButton})) {
        $enabled = Test-Path -LiteralPath (Join-Path $Release ($item.name + "-auto.enabled"))
        $item.button.Content = $item.name.ToUpper() + " AUTO: " + $(if ($enabled) { "ON" } else { "OFF" })
        try {
            $s = Get-Content -Raw -LiteralPath (Join-Path $Release ("deploy-" + $item.name + ".json")) -ErrorAction Stop | ConvertFrom-Json
            $suffix = if ($s.sha -match '^[0-9a-f]{40}$') { " | " + $s.sha.Substring(0,7) } else { "" }
            switch ($s.status) {
                "success" { Set-Label $item.label ("OK" + $suffix) $good }
                "recovered" { Set-Label $item.label "Odzyskano" $warn }
                "deferred" { Set-Label $item.label "Odroczono" $warn }
                "attempting" { Set-Label $item.label "W toku / przerwano" $warn }
                default { Set-Label $item.label ("Blad " + $s.code) $bad }
            }
        } catch { Set-Label $item.label "Brak raportu" $muted }
    }
}

function Test-CameraRegistration($Camera) {
    if (-not $Camera -or $Camera.dll_sha256 -cnotmatch '^[a-f0-9]{64}$') { return $false }
    try {
        $Id="{9BE4E87A-64FC-4C32-AF43-7921723D8C61}"
        $Server=(Get-Item -LiteralPath "HKLM:\SOFTWARE\Classes\CLSID\$Id\InprocServer32").GetValue("")
        $Device=Get-ItemProperty -LiteralPath "HKLM:\SOFTWARE\Classes\CLSID\{860BB310-5D01-11D0-BD3B-00A0C911CE86}\Instance\$Id"
        $Expected=Join-Path ([Environment]::GetFolderPath("ProgramFiles")) ("NikioCamVirtualCamera-"+$Camera.dll_sha256+"\NikioCamVirtualCamera.dll")
        return ($Server -ceq $Expected -and $Device.FriendlyName -ceq "NikioCam" -and (Test-Path -LiteralPath $Expected -PathType Leaf))
    } catch { return $false }
}
function Start-CameraAuto {
    if ($script:Worker -or $script:Closing -or $script:ReloadPending -or -not $script:Enabled) { return $false }
    if (Test-Path -LiteralPath (Join-Path $Release "camera-auto.disabled")) { return $false }
    if (Test-Path -LiteralPath (Join-Path $Release "host-recovery.hold")) { return $false }
    if (Get-Process -Name NikioCam,CamDroid,obs64,obs32 -ErrorAction SilentlyContinue) { return $false }
    $Receipt=Read-State (Join-Path $Release "last-success-DEV.json")
    if (-not $Receipt -or $Receipt.manifest -cnotmatch '^build-\d{8}-\d{6}-\d{3}\.json$') { return $false }
    $Manifest=Read-State (Join-Path $Release $Receipt.manifest)
    $StateFile=Join-Path $Release "camera-setup.json"
    $Camera=Read-State $StateFile
    if (-not $Camera -and (Test-Path -LiteralPath $StateFile)) { return $false }
    if (-not (Get-NikioCameraEligibility $Receipt $Manifest $Camera $script:TargetSha $true (Test-CameraRegistration $Camera))) { return $false }
    return (Launch-Worker "CAMERA" (Join-Path $PSScriptRoot "build_virtual_camera.ps1") (" -ExpectedHead " + $script:TargetSha + " -Install"))
}
function Refresh-BuildState {
    $State = Read-State $StatePath
    $Receipt = Read-State (Join-Path $Release "last-success-DEV.json")
    $Exists = Test-Path -LiteralPath $Exe -PathType Leaf
    $Hold = Test-Path -LiteralPath (Join-Path $Release "host-recovery.hold")
    $Kind = Get-NikioBuildStatus $State $Exists
    if ($Hold) { $Kind = "RECOVERY" }
    $InstalledSha = "-"
    $BuiltAt = ""
    if ($Receipt -and $Receipt.sha -cmatch '^[0-9a-f]{40}$' -and $Receipt.manifest -cmatch '^build-\d{8}-\d{6}-\d{3}\.json$') {
        $Manifest = Read-State (Join-Path $Release $Receipt.manifest)
        if (Get-NikioCompletedDev $Receipt $Manifest) {
            $InstalledSha = Short-Sha $Receipt.sha
            $BuiltAt = [string]$Manifest.built_at
            if ($script:TargetSha -ceq $Receipt.sha) { $script:TargetVersion = $Receipt.version }
        }
    }
    if ($Exists) {
        $Item = Get-Item -LiteralPath $Exe
        $Key = "$($Item.LastWriteTimeUtc.Ticks)|$($Item.Length)"
        if ($Key -cne $script:ExeKey) {
            $script:ExeKey = $Key
            $script:ExeVersion = [Diagnostics.FileVersionInfo]::GetVersionInfo($Exe).ProductVersion
            if (-not $script:ExeVersion) { $script:ExeVersion = "-" }
        }
    } else { $script:ExeKey=""; $script:ExeVersion="-" }
    $DevReport = Read-State (Join-Path $Release "report-DEV.json")
    if (-not $script:TargetVersion -and $DevReport.sha -ceq $script:TargetSha -and $DevReport.version -cmatch '^[0-9.]+-nikio$') { $script:TargetVersion = $DevReport.version }
    $TargetVersion = if ($script:TargetVersion) { $script:TargetVersion } else { "-" }
    Set-Label $VersionValue ("EXE lokalny: " + $script:ExeVersion + " / Docelowa: " + $TargetVersion) $fg
    Set-Label $TargetShaValue ("Docelowy SHA: " + (Short-Sha $script:TargetSha)) $muted
    Set-Label $InstalledShaValue ("Potwierdzony DEV SHA: " + $InstalledSha) $muted
    Set-Label $LastSuccessValue ("Ostatnia udana aktualizacja: " + (Get-NikioSuccessAge $BuiltAt ([datetimeoffset]::Now))) $good
    Set-Label $CheckValue ("Ostatnie sprawdzenie: " + $(if($script:LastCheck){$script:LastCheck}else{"-"})) $muted
    Set-Label $InstallValue $(if($Exists){"EXE: dostepny"}else{"EXE: brak"}) $(if($Exists){$good}else{$warn})
    $Tests = @()
    if ($DevReport.sha -ceq $script:TargetSha -and $DevReport.tests) {
        foreach ($Property in $DevReport.tests.PSObject.Properties) {
            $Record = $Property.Value
            if ($null -ne $Record.run -and $null -ne $Record.failures -and $null -ne $Record.errors) {
                $Tests += "$($Property.Name): $($Record.run), F:$($Record.failures), E:$($Record.errors), S:$($Record.skipped)"
            }
        }
    }
    Set-Label $TestsValue ("Testy: " + $(if($Tests.Count){$Tests -join " | "}else{"-"})) $muted
    $Color = $muted
    $Text = switch ($Kind) {
        "SUCCESS" { $Color=$good; "Ostatni DEV: OK" }
        "FAILED" { $Color=$bad; "Ostatni DEV: blad " + $State.exit_code }
        "ATTEMPTED" { $Color=$warn; "DEV: rozpoczecie / przerwany" }
        "DEFERRED" { $Color=$warn; "DEV: odroczony" }
        "RECOVERY" { $Color=$warn; "Odzyskiwanie / wstrzymano" }
        "MISSING" { $Color=$warn; "Brak EXE" }
        default { "Brak historii DEV" }
    }
    $FailureDetail = Get-NikioDevFailure $DevReport $script:TargetSha
    $SdkState = Read-State (Join-Path $Release "sdk-setup.json")
    $RequiredSdk = ""
    try { $RequiredSdk = Get-NikioCompileSdk $Repo } catch {}
    if ($SdkState.status -eq "ready" -and $RequiredSdk -and $SdkState.api -ceq $RequiredSdk) { $SdkButton.Content="Android SDK gotowy / sprawdz"; $SdkButton.ToolTip = "API " + $RequiredSdk }
    elseif ($SdkState.status -eq "ready" -and $RequiredSdk) { $SdkButton.Content="Przygotuj Android SDK " + $RequiredSdk; $SdkButton.ToolTip = "Wymagana inna platforma SDK; zachowaj dotychczasowe pakiety." }
    elseif ($SdkState.status -eq "failed") { $SdkButton.Content="Ponow przygotowanie SDK"; if ($SdkState.step -match '^[a-z-]+$' -and $SdkState.package -match '^(platforms;android-\d{1,3}(?:\.\d{1,2})?|build-tools;36\.0\.0|platform-tools)$') { $SdkButton.ToolTip = "Blad: " + $SdkState.package + " / " + $SdkState.step } else { $SdkButton.ToolTip = "Blad konfiguracji: zobacz log USB/OBS" } }
    else { $SdkButton.Content="Przygotuj Android SDK" }
    Set-Label $BuildValue $(if ($FailureDetail) {$FailureDetail} else {$Text}) $Color
    if (-not $script:Worker -and -not $script:Closing) {
        $Progress.IsIndeterminate = $false
        if ($Kind -eq "SUCCESS" -and $State.sha -ceq $script:TargetSha -and $script:LastDevCode -eq 0) { $Progress.Value=6; Set-Label $RunValue "GOTOWY" $good; Set-Label $StageValue "DEV aktualny i potwierdzony" $muted }
        elseif ($Kind -in @("FAILED","ATTEMPTED","RECOVERY") -or $script:LastDevCode -eq 1) { Set-Label $RunValue "WYMAGA UWAGI" $warn; Set-Label $StageValue $(if ($FailureDetail) {$FailureDetail} else {$Text}) $Color }
        elseif ($Kind -eq "DEFERRED" -or $script:LastDevCode -eq 75) {
            Set-Label $RunValue "ODROCZONO" $warn
            $Reason = switch ($State.reason) {
                "receiver-running" { "Zamknij NikioCam. DEV czeka bez kompilacji." }
                "obs-running" { "Zamknij OBS. DEV czeka bez kompilacji." }
                "publication-deferred" { "Podmiana odroczona; wznowienie po sprawdzeniu artefaktow." }
                default { "DEV czeka na zwolnienie blokady." }
            }
            Set-Label $StageValue $Reason $warn
        }
        if (-not $script:Enabled) { Set-Label $RunValue "WSTRZYMANO" $warn }
    }
    $Idle = -not $script:Worker -and -not $script:Closing -and -not $script:ReloadPending
    $Ready = $Idle -and $Kind -eq "SUCCESS" -and $State.sha -ceq $script:TargetSha -and $script:LastDevCode -eq 0
    $AndroidButton.IsEnabled=$Ready; $ReleaseButton.IsEnabled=$Ready; $AuditButton.IsEnabled=$Ready; $SignedObsButton.IsEnabled=$Ready; $ObsButton.IsEnabled=$Ready
    $RetryButton.IsEnabled=$Idle; $OpenButton.IsEnabled=$Idle -and $Exists -and -not $Hold
    $CameraSetupButton.IsEnabled=$Idle -and $Exists -and -not $Hold -and $Receipt.sha -ceq $script:TargetSha -and (Get-NikioCompletedDev $Receipt $Manifest)
    $Camera=Read-State (Join-Path $Release "camera-setup.json")
    if ($script:Worker -and $script:WorkerMode -eq "CAMERA") {
        $CameraStep = if ($Camera.step -cmatch '^[a-z-]{1,32}$') { $Camera.step } else { "start" }
        Set-Label $CameraSetupValue ("Kamera NikioCam: "+$CameraStep) $accent
    } elseif ($Camera.sha -ceq $script:TargetSha -and $Camera.status -eq "ready" -and (Test-CameraRegistration $Camera)) {
        Set-Label $CameraSetupValue "Kamera NikioCam: COM OK (sprawdz obraz)" $good
    } elseif ($Camera.sha -ceq $script:TargetSha -and $Camera.status -in @("failed","attempting")) {
        $CameraStep = if ($Camera.step -cmatch '^[a-z-]{1,32}$') { $Camera.step } else { "nieznany" }
        Set-Label $CameraSetupValue ("Kamera NikioCam: wymaga uwagi / "+$CameraStep) $warn
    } else {
        Set-Label $CameraSetupValue "Kamera NikioCam: oczekuje na aktualny DEV / zamkniecie OBS" $muted
    }
    $Check.IsEnabled=$Idle -and $script:Enabled
    $ReleaseConfigButton.IsEnabled=$Idle; $AutoReleaseButton.IsEnabled=$Idle; $SdkButton.IsEnabled=$Idle
    foreach ($Button in @($AutoObsButton,$AutoAndroidButton,$RecoverAndroidButton,$RecoverObsButton,$RecoverHostButton)) { $Button.IsEnabled=$Idle }
    $AutoRetryButton.IsEnabled=$Ready -and (Test-Path -LiteralPath $AutoConsent)
}
function Refresh-ReleaseState {
    $Report = Read-State (Join-Path $Release "report-RELEASE.json")
    $Auto = Read-State $AutoPath
    $On = Test-Path -LiteralPath $AutoConsent
    $AutoReleaseButton.IsChecked = $On
    if (-not $On) { Set-Label $AutoReleaseValue "Wylaczony" $muted }
    elseif (-not $Auto) {
        if (Test-Path -LiteralPath $AutoPath) { Set-Label $AutoReleaseValue "Uszkodzony stan AUTO - wybierz Ponow AUTO" $bad }
        else { Set-Label $AutoReleaseValue "Oczekuje na poprawny DEV" $warn }
    }
    else {
        $Text = switch ($Auto.status) {
            "candidate" { "Podpisany kandydat / odbior" }
            "attempting" { "W toku / przerwany" }
            "deferred" { "Odroczony" }
            "failed" { "Blad " + $Auto.code }
            default { "Nieznany stan" }
        }
        $Color = if ($Auto.status -eq "failed") { $bad } else { $warn }
        Set-Label $AutoReleaseValue ($Text + " | " + (Short-Sha $Auto.sha)) $Color
    }
    if ($script:Worker -and $script:WorkerMode -in @("AUTO","RELEASE","AUDIT")) { return }
    $ReleaseProgress.IsIndeterminate=$false
    if (-not $Report) { Set-Label $ReleaseValue "Reczny RELEASE: na zadanie" $muted; $ReleaseProgress.Value=0; return }
    $Text = "RELEASE: " + $Report.result
    $Color=$warn
    switch ($Report.result) {
        "failed" { $Text="RELEASE: blad"; $Color=$bad; $ReleaseProgress.Value=0 }
        "incomplete" {
            if ($Report.diagnostic.step -eq "installed-audit" -and $Report.code -eq 0) { $Text="Pliki instalacji OK / odbior"; $ReleaseProgress.Value=5 }
            elseif ($Report.diagnostic.step -eq "production-package" -and $Report.code -eq 0) { $Text="Podpisany ZIP / odbior"; $ReleaseProgress.Value=5 }
            else { $Text="RELEASE: niepelny"; $ReleaseProgress.Value=0 }
        }
        "success" { $Text="RELEASE: raport OK"; $Color=$good; $ReleaseProgress.Value=5 }
    }
    if ($Report.sha -cne $script:TargetSha) { $Color=$muted; $ReleaseProgress.Value=0; $Text += " (starszy SHA)" }
    Set-Label $ReleaseValue $Text $Color
    Set-Label $ReleaseStage ("SHA: " + (Short-Sha $Report.sha) + " | " + [string]$Report.diagnostic.step) $muted
}
function Launch-Worker([string]$Mode,[string]$Path,[string]$Extra="") {
    if ($script:Worker -or $script:Closing -or $script:ReloadPending) { return $false }
    $Group = Get-NikioLogGroup $Mode
    $script:WorkerMode = $Mode
    $script:StdOut = Get-LogPath $Group "stdout"
    $script:StdErr = Get-LogPath $Group "stderr"
    $script:LogPrefix = Limit-NikioLog ($script:LogBuffers[$Group] + [Environment]::NewLine + "--- " + (Get-Date -Format "HH:mm:ss") + " | " + $Mode + " ---" + [Environment]::NewLine) 36000
    $script:LastOutputKey = ""; $script:StageSeen=$false
    $script:Deadline = $script:Clock.Elapsed.TotalSeconds + 30
    $Arg = '-NoProfile -NonInteractive -ExecutionPolicy Bypass -File "' + $Path + '"' + $Extra
    try {
        $script:Worker = Start-Process -FilePath $PowerShell -ArgumentList $Arg -WorkingDirectory $Repo -WindowStyle Hidden -RedirectStandardOutput $script:StdOut -RedirectStandardError $script:StdErr -PassThru
        $null = $script:Worker.Handle
        if ($Mode -eq "DEV") { Set-Label $RunValue "SPRAWDZANIE" $accent; $Progress.IsIndeterminate=$true }
        elseif ($Mode -in @("RELEASE","AUTO","AUDIT")) { Set-Label $ReleaseValue ("RELEASE: " + $Mode) $accent; Set-Label $ReleaseStage "Uruchamianie" $muted; $ReleaseProgress.Value=0; $ReleaseProgress.IsIndeterminate=$true }
        else { Set-Label $RunValue $Mode $accent }
        Set-Label $TimeValue "Nastepne sprawdzenie: w toku" $muted
        if ($Mode -ne "DEV" -or $script:LogView -eq "DEV") { Select-Log $Group }
        Refresh-BuildState
        return $true
    } catch {
        if ($script:Worker) { return $true }
        $script:LogBuffers[$Group] = Limit-NikioLog ($script:LogPrefix + $_.Exception.Message) 48000
        Render-Log
        Set-Label $RunValue "Blad uruchomienia" $bad
        return $false
    }
}
function Start-SdkSetup {
    if ($script:Worker -or $script:Closing -or $script:ReloadPending) { return }
    if ([Windows.Forms.MessageBox]::Show("Przygotowac Android SDK? Builder wykorzysta zainstalowane narzedzia albo pobierze brakujace oficjalne pakiety Google. Warunki: https://developer.android.com/studio. Licencje zatwierdzisz w oknie instalatora. Bez instalacji aplikacji na telefonie.","NikioCam SDK","YesNo") -ne "Yes") { return }
    try {
        $Path = Join-Path $PSScriptRoot "setup_android_sdk.ps1"
        $Arg = '-NoProfile -ExecutionPolicy Bypass -File "' + $Path + '"'
        $script:WorkerMode="SDK"
        $script:Worker=Start-Process -FilePath $PowerShell -ArgumentList $Arg -WorkingDirectory $Repo -WindowStyle Normal -PassThru
        $null=$script:Worker.Handle
        $script:LogBuffers["COMPONENTS"]="Konfiguracja Android SDK w osobnym oknie instalatora."
        Select-Log "COMPONENTS"
        Set-Label $RunValue "ANDROID SDK" $accent
        Set-Label $StageValue "Konfiguracja i licencje" $muted
        Refresh-BuildState
    } catch { Set-Label $RunValue "Blad startu SDK" $bad }
}
function Start-Cycle {
    if ($script:Worker -or -not $script:Enabled -or $script:Closing) { return }
    if ($script:ReloadPending) { $script:ExitCode=76; $Form.Close(); return }
    $Extra = " -Once"
    if ($script:RetryNext) { $Extra += " -Retry" }
    [void](Launch-Worker "DEV" $WorkerPath $Extra)
}
function Start-ReleaseCandidate {
    if ($script:Worker -or $script:Closing -or $script:ReloadPending) { return }
    if ([Windows.Forms.MessageBox]::Show("Zbudowac podpisany APK, host, OBS i instalator z aktualnego DEV? Wymaga lokalnych kluczy i narzedzi. Bez instalacji i publikacji.","NikioCam RELEASE","YesNo") -ne "Yes") { return }
    [void](Launch-Worker "RELEASE" (Join-Path $PSScriptRoot "build_signed_release.ps1") (" -ExpectedHead " + $script:TargetSha))
}
function Start-AutoRelease([switch]$RetryAuto) {
    if ($script:Worker -or $script:Closing -or $script:ReloadPending -or (-not $script:Enabled -and -not $RetryAuto)) { return $false }
    $Dev = Read-State $StatePath; $Auto = Read-State $AutoPath
    if ($script:LastDevCode -ne 0 -or (Test-Path -LiteralPath (Join-Path $Release "host-recovery.hold"))) { return $false }
    if (-not $Auto -and (Test-Path -LiteralPath $AutoPath) -and -not $RetryAuto) { Set-Label $AutoReleaseValue "Uszkodzony stan AUTO - wybierz Ponow AUTO" $bad; return $false }
    if (-not (Get-NikioAutoEligibility $Dev $Auto (Test-Path -LiteralPath $AutoConsent) ([bool]$RetryAuto) $script:TargetSha)) { return $false }
    if (Get-Process -Name NikioCam,CamDroid -ErrorAction SilentlyContinue) { return $false }
    $Extra = " -ExpectedHead " + $script:TargetSha
    if ($RetryAuto) { $Extra += " -Retry" }
    return (Launch-Worker "AUTO" (Join-Path $PSScriptRoot "build_release_auto.ps1") $Extra)
}
function Start-InstalledReleaseAudit([switch]$DeployObs) {
    if ($script:Worker -or $script:Closing -or $script:ReloadPending) { return }
    $Dialog = New-Object Microsoft.Win32.OpenFileDialog
    $Dialog.Title="Wybierz lokalny podpisany pakiet aktualnej wersji"
    $Dialog.Filter="NikioCam signed ZIP|NikioCam-SIGNED-CANDIDATE.zip"
    $Dialog.InitialDirectory=Join-Path $Release "production"
    $Dialog.CheckFileExists=$true
    if (-not $Dialog.ShowDialog($Form)) { return }
    $Archive=$Dialog.FileName
    if ($DeployObs) {
        if ([Windows.Forms.MessageBox]::Show("Zainstalowac podpisana wtyczke OBS? Zamknij OBS i NikioCam. DEV OBS AUTO zostanie wylaczone; poprzednia wtyczka pozostanie do rollbacku.","NikioCam RELEASE","YesNo") -ne "Yes") { return }
        [void](Launch-Worker "OBS" (Join-Path $PSScriptRoot "deploy_component.ps1") (' -Component obs -SignedArchive "' + $Archive + '"'))
    } else { [void](Launch-Worker "AUDIT" (Join-Path $PSScriptRoot "audit_installed_release.ps1") (' -Archive "' + $Archive + '"')) }
}
function Start-Component([string]$Component,[switch]$Recover) {
    if ($script:Worker -or $script:Closing -or $script:ReloadPending) { return }
    $message = if ($Component -eq "host") { "Zamknij OBS i NikioCam. Odzyskac przerwana podmiane lub zamienic odbiornik z poprzednia wersja? AUTO zostanie wstrzymane do recznego Ponow." }
        elseif ($Recover) { "Zamknij OBS i odbiornik. Upewnij sie, ze nie trwa instalacja APK ani inna aktualizacja. Wykonac odzyskiwanie $Component? AUTO zostanie wylaczone. OBS: wznow przerwane odzyskiwanie lub zamien aktualna wtyczke z poprzednia." }
        elseif ($Component -eq "android") { "Zatrzymaj kamere i zamknij odbiornik. Zainstalowac zweryfikowany APK USB?" }
        else { "Zamknij OBS i odbiornik. Zbudowac i zainstalowac wtyczke OBS, zachowac poprzednie kopie i przeniesc zgodna stara instalacje, jesli istnieje? Konfliktujace instalacje nie beda zmieniane." }
    if ([Windows.Forms.MessageBox]::Show($message,"NikioCam","YesNo") -ne "Yes") { return }
    $path = Join-Path $PSScriptRoot "deploy_component.ps1"
    if ($Component -eq "host") { $path = Join-Path $PSScriptRoot "recover_host.ps1" }
    $Extra = ""
    if ($Component -ne "host") {
        $Extra += " -Component " + $Component
        if ($Recover) { $Extra += " -Recover" }
        elseif ($Component -eq "obs") { $Extra += " -MigrateLegacy" }
    }
    [void](Launch-Worker ($Component.ToUpper()) $path $Extra)
}

function Complete-Cycle {
    $script:Worker.WaitForExit()
    $Code = $script:Worker.ExitCode
    if ($null -eq $Code) { $Code=1 }
    Refresh-Log -Force
    $Mode=$script:WorkerMode; $Group=Get-NikioLogGroup $Mode
    $script:LogBuffers[$Group]=Limit-NikioLog ($script:LogBuffers[$Group]+[Environment]::NewLine+"Kod cyklu: $Code"+[Environment]::NewLine) 48000
    $script:Worker.Dispose(); $script:Worker=$null
    Render-Log
    if ($Mode -eq "DEV") {
        $script:LastDevCode=$Code; $script:LastCheck=Get-Date -Format "dd.MM.yyyy HH:mm:ss"
        $Progress.IsIndeterminate=$false
        if ($Code -ne 75) { $script:RetryNext=$false }
        if ($Code -eq 0) {
            $Dev=Read-State $StatePath
            if ($Dev.status -eq "success" -and $Dev.sha -ceq $script:TargetSha) { $Progress.Value=6 }
        } elseif ($Code -eq 75) { Set-Label $RunValue "ODROCZONO" $warn }
        else { Set-Label $RunValue "BLAD DEV" $bad }
    } elseif ($Mode -in @("RELEASE","AUTO","AUDIT")) {
        $ReleaseProgress.IsIndeterminate=$false
        if ($Code -eq 0) { $ReleaseProgress.Value=5 } elseif ($Code -ne 75) { Set-Label $ReleaseValue "Blad RELEASE" $bad }
    }
    $script:Deadline=$script:Clock.Elapsed.TotalSeconds+30
    foreach ($Path in @($script:GuiPath,$PolicyPath,$LayoutPath)) {
        try { if ((Get-FileHash -LiteralPath $Path).Hash -cne $script:UiHashes[$Path]) { $script:ReloadPending=$true } } catch {}
    }
    if ($script:Closing) { $Form.Close(); return }
    if ($script:ReloadPending -and $script:Enabled) { $script:ExitCode=76; $Form.Close(); return }
    Refresh-BuildState; Refresh-ReleaseState; Refresh-ComponentState; Refresh-ReportState
    if ($Mode -eq "SDK" -and $Code -ne 0) {
        $SdkState = Read-State (Join-Path $Release "sdk-setup.json")
        $Details = "SDK: " + $SdkState.step + " / " + $SdkState.reason + " / " + $SdkState.package + " / kod " + $SdkState.native_code
        $script:LogBuffers["COMPONENTS"] = Limit-NikioLog ($script:LogBuffers["COMPONENTS"] + [Environment]::NewLine + $Details) 48000
        Select-Log "COMPONENTS"
    }
    if ($Mode -eq "SDK" -and $Code -eq 0) { $script:RetryNext=$true; if ($script:Enabled) { Start-Cycle; return } }
    if ($Mode -eq "DEV" -and $Code -eq 0 -and (Start-CameraAuto)) { return }
    if ($Mode -eq "DEV" -and $Code -eq 0 -and (Start-AutoRelease)) { return }
    if (-not $script:Enabled) { Set-Label $TimeValue "Nastepne sprawdzenie: -" $muted }
}
try {
    $Xml = [xml][IO.File]::ReadAllText($LayoutPath)
    $Reader=[Xml.XmlNodeReader]::new($Xml)
    try { $Form=[Windows.Markup.XamlReader]::Load($Reader) } finally { $Reader.Close() }
    foreach ($Name in @("MainTabs","RunValue","StageValue","TimeValue","CheckValue","LastSuccessValue","VersionValue","TargetShaValue","InstalledShaValue","Progress","TestsValue","InstallValue","BuildValue","SdkButton","Check","RetryButton","Toggle","OpenButton","CameraSetupButton","CameraSetupValue","ReleaseValue","ReleaseStage","ReleaseProgress","ReleaseButton","ReleaseConfigButton","DistButton","AuditButton","AutoReleaseButton","AutoReleaseValue","AutoRetryButton","ReportButton","ReportValue","ConnectReportsButton","IssuesButton","AndroidValue","AndroidButton","AutoAndroidButton","RecoverAndroidButton","RecoverHostButton","ObsValue","ObsButton","AutoObsButton","SignedObsButton","RecoverObsButton","DevLogBtn","AutoLogBtn","ReleaseLogBtn","ComponentLogBtn","FolderButton","CopyButton","Log","Site","Support")) {
        $Control=$Form.FindName($Name)
        if (-not $Control) { throw "Missing builder layout control: $Name" }
        Set-Variable -Name $Name -Value $Control
    }
    foreach ($Group in @("DEV","AUTO","RELEASE","COMPONENTS")) {
        $script:LogBuffers[$Group]=Limit-NikioLog ((Read-Tail (Get-LogPath $Group "stdout"))+[Environment]::NewLine+(Read-Tail (Get-LogPath $Group "stderr"))) 48000
    }
    $DevLogBtn.Add_Checked({ $script:LogView="DEV"; Render-Log })
    $AutoLogBtn.Add_Checked({ $script:LogView="AUTO"; Render-Log })
    $ReleaseLogBtn.Add_Checked({ $script:LogView="RELEASE"; Render-Log })
    $ComponentLogBtn.Add_Checked({ $script:LogView="COMPONENTS"; Render-Log })
    $Toggle.Add_Click({
        $script:Enabled=-not $script:Enabled
        if ($script:Enabled) {
            $Toggle.Content="Zatrzymaj bezpiecznie"
            if (-not $script:Worker) { $script:Deadline=0; Start-Cycle }
        } else {
            $Toggle.Content="Start"
            if ($script:Worker) { Set-Label $RunValue "Zatrzymanie po cyklu" $warn }
            else { Set-Label $RunValue "WSTRZYMANO" $warn; Set-Label $TimeValue "Nastepne sprawdzenie: -" $muted }
        }
    })
    $SdkButton.Add_Click({ Start-SdkSetup })
    $Check.Add_Click({ if ($script:Enabled -and -not $script:Worker) { Start-Cycle } })
    $RetryButton.Add_Click({
        if (-not $script:Worker -and -not $script:Closing) {
            $script:RetryNext=$true; $script:Enabled=$true; $Toggle.Content="Zatrzymaj bezpiecznie"; Start-Cycle
        }
    })
    $CameraSetupButton.Add_Click({
        if ($script:Worker -or $script:Closing -or $script:ReloadPending -or -not $CameraSetupButton.IsEnabled) { return }
        if ([Windows.Forms.MessageBox]::Show("Ponowic przygotowanie kamery NikioCam? Zamknij OBS i odbiornik. Gotowy lokalny pakiet zostanie uzyty bez ponownej kompilacji. Windows moze poprosic o zgode administratora.","NikioCam","YesNo") -ne "Yes") { return }
        [void](Launch-Worker "CAMERA" (Join-Path $PSScriptRoot "build_virtual_camera.ps1") (" -ExpectedHead " + $script:TargetSha + " -Install"))
    })
    $OpenButton.Add_Click({
        if (-not $script:Worker -and (Test-Path -LiteralPath $Exe)) {
            try { Start-Process -FilePath $Exe -WorkingDirectory (Split-Path -Parent $Exe) }
            catch { [void][Windows.MessageBox]::Show($_.Exception.Message,"NikioCam") }
        }
    })
    $AutoReleaseButton.Add_Click({
        if ($script:Worker -or $script:Closing) { Refresh-ReleaseState; return }
        if ($AutoReleaseButton.IsChecked) {
            if ([Windows.Forms.MessageBox]::Show("Automatycznie budowac lokalny podpisany kandydat po poprawnym DEV, raz na SHA? Wymaga wlasnych certyfikatow. Nie instaluje i nie publikuje.","NikioCam RELEASE AUTO","YesNo") -eq "Yes") { New-Item -ItemType File -Path $AutoConsent -Force | Out-Null }
        } elseif (Test-Path -LiteralPath $AutoConsent) { Remove-Item -LiteralPath $AutoConsent -Force }
        Refresh-ReleaseState; Refresh-BuildState
        if ($script:Enabled) { [void](Start-AutoRelease) }
    })
    $AutoRetryButton.Add_Click({ [void](Start-AutoRelease -RetryAuto) })
    $DistButton.Add_Click({
        $Folder=Join-Path $Release "production"
        if (Test-Path -LiteralPath $Folder) { Start-Process explorer.exe -ArgumentList ('"'+$Folder+'"') }
        else { [void][Windows.MessageBox]::Show("Brak lokalnych paczek RELEASE.","NikioCam") }
    })
    $IssuesButton.Add_Click({ Start-Process "https://github.com/nikiokontakt2-hue/NikioCam-Diagnostics/issues" })
    $FolderButton.Add_Click({ Start-Process explorer.exe -ArgumentList ('"'+$Release+'"') })
    $CopyButton.Add_Click({
        $Summary=@("NikioCam | BUILDER",$RunValue.Text,$StageValue.Text,$VersionValue.Text,$TargetShaValue.Text,$InstalledShaValue.Text,$BuildValue.Text,$TestsValue.Text,$ReleaseValue.Text,$ReleaseStage.Text,$AutoReleaseValue.Text,$ReportValue.Text,$AndroidValue.Text,$ObsValue.Text) -join [Environment]::NewLine
        $Dev = Read-State (Join-Path $Release "report-DEV.json")
        if (-not $script:Worker -and $Dev.sha -ceq $script:TargetSha -and $Dev.result -eq "failed") {
            foreach ($Suite in @("deployment","reporter","receiver","android")) {
                $Record = $Dev.tests.$Suite
                if ($Record) {
                    foreach ($Name in @($Record.failed_tests | Select-Object -First 24)) {
                        if ($Name -cmatch '^test_[A-Za-z0-9_]{1,64}\.[A-Za-z_][A-Za-z0-9_]{0,63}\.test_[A-Za-z0-9_]{1,64}$' -or ($Suite -eq "android" -and $Name -cmatch '^[A-Za-z]{1,64}Test$')) {
                            $Summary += [Environment]::NewLine + "FAIL $Suite : $Name"
                        }
                    }
                }
            }
        }
        if (-not $script:Worker -and $Dev.sha -ceq $script:TargetSha -and $Dev.result -eq "failed" -and $Dev.diagnostic.step -in @("gradle-clean","gradle-debug")) {
            $Stem = $Dev.diagnostic.step
            $Native = Read-State (Join-Path $Release ($Stem + "-result.json"))
            if ($Native.sha -ceq $Dev.sha -and $Native.status -eq "failed") {
                $Summary += [Environment]::NewLine + "Gradle: $($Native.reason) / kod $($Native.native_code)"
                $Raw = (Read-NikioGradleTail (Join-Path $Release ($Stem + ".stderr.log"))) + [Environment]::NewLine + (Read-NikioGradleTail (Join-Path $Release ($Stem + ".stdout.log")))
                $Excerpt = Get-NikioGradleExcerpt $Raw
                if ($Excerpt) {
                    $Summary += [Environment]::NewLine + "--- Lokalny fragment DEV; sprawdz przed udostepnieniem ---" + [Environment]::NewLine + $Excerpt
                }
            }
        }
        try { [Windows.Clipboard]::SetText($Summary) } catch { [void][Windows.MessageBox]::Show("Nie mozna skopiowac raportu.","NikioCam") }
    })
    $Site.Add_Click({ Start-Process "https://nikio.pl" })
    $Support.Add_Click({ Start-Process "https://tipply.pl/@nikio" })
    $AndroidButton.Add_Click({ Start-Component "android" })
    $ObsButton.Add_Click({ Start-Component "obs" })
    $RecoverAndroidButton.Add_Click({ Start-Component "android" -Recover })
    $RecoverObsButton.Add_Click({ Start-Component "obs" -Recover })
    $RecoverHostButton.Add_Click({ Start-Component "host" -Recover })
    $AutoObsButton.Add_Click({
        if ($script:Worker -or $script:Closing) { return }
        $consent = Join-Path $Release "obs-auto.enabled"
        if (Test-Path -LiteralPath $consent) { Remove-Item -LiteralPath $consent -Force }
        elseif ([Windows.Forms.MessageBox]::Show("Eksperymentalna automatyczna kompilacja i instalacja OBS po udanym DEV, tylko gdy OBS i odbiornik zamkniete? Bez automatycznego podnoszenia uprawnien. Nie uruchamiaj OBS w trakcie podmiany.", "NikioCam OBS", "YesNo") -eq "Yes") {
            New-Item -ItemType File -Path $consent -Force | Out-Null
        }
        Refresh-ComponentState
    })
    $AutoAndroidButton.Add_Click({
        if ($script:Worker -or $script:Closing) { return }
        $consent = Join-Path $Release "android-auto.enabled"
        if (Test-Path -LiteralPath $consent) {
            Remove-Item -LiteralPath $consent -Force
            [void][Windows.Forms.MessageBox]::Show("Automatyczne aktualizacje Android wylaczone.","NikioCam")
        } elseif (-not (Test-Path -LiteralPath (Join-Path $Release "android-pair.json"))) {
            [void][Windows.Forms.MessageBox]::Show("Najpierw wykonaj reczna aktualizacje USB, aby przypisac telefon.","NikioCam")
        } elseif ([Windows.Forms.MessageBox]::Show("Zezwolic na automatyczna instalacje tylko przypisanego telefonu z rezerwacja START? Pierwsza aktualizacja do 0.6.88 musi byc reczna.", "NikioCam", "YesNo") -eq "Yes") {
            New-Item -ItemType File -Path $consent -Force | Out-Null
            # Keep previous failure/attempt state; explicit update retries it.
        }
        Refresh-ComponentState
    })
    $ReleaseConfigButton.Add_Click({
        if ($script:Worker -or $script:Closing -or $script:ReloadPending) { return }
        $path = Join-Path $PSScriptRoot "configure_release.ps1"
        try {
            $arg = '-NoProfile -STA -ExecutionPolicy Bypass -File "' + $path + '"'
            $process = Start-Process -FilePath $PowerShell -ArgumentList $arg -WorkingDirectory $Repo -WindowStyle Normal -PassThru -Wait
            if ($process) { $process.Dispose() }
        } catch { [void][Windows.Forms.MessageBox]::Show("Nie uruchomiono konfiguracji podpisow.","NikioCam") }
    })
    $ConnectReportsButton.Add_Click({
        if ($script:Closing -or $script:ReloadPending) { return }
        if (Test-Path -LiteralPath (Join-Path $Release "reports-disabled")) { return }
        $script:ReportDeadline = 0.0
        Invoke-ReporterTick
        Refresh-ReportState
    })
    $ReleaseButton.Add_Click({ Start-ReleaseCandidate })
    $AuditButton.Add_Click({ Start-InstalledReleaseAudit })
    $SignedObsButton.Add_Click({ Start-InstalledReleaseAudit -DeployObs })
    $ReportButton.Add_Click({
        $disabled = Join-Path $Release "reports-disabled"
        if ($ReportButton.IsChecked) {
            if (Test-Path -LiteralPath $disabled) { Remove-Item -LiteralPath $disabled -Force }
            $script:ReportDeadline = 0.0
            Invoke-ReporterTick
        } else {
            New-Item -ItemType File -Path $disabled -Force | Out-Null
        }
        Refresh-ReportState
    })

    $Timer=New-Object Windows.Threading.DispatcherTimer
    $Timer.Interval=[TimeSpan]::FromSeconds(1)
    $Timer.Add_Tick({
        try {
            Invoke-ReporterTick
            if ($script:Worker) {
                Refresh-Log
                if ($script:Worker.HasExited) { Complete-Cycle }
            } elseif ($script:Enabled -and -not $script:Closing) {
                $Remaining=Get-NikioCountdown $script:Clock.Elapsed.TotalSeconds $script:Deadline
                Set-Label $TimeValue ("Nastepne sprawdzenie: " + $Remaining + " s") $accent
                if ($Remaining -eq 0) { Start-Cycle }
            }
            if (-not $script:Closing) { Refresh-BuildState; Refresh-ReleaseState; Refresh-ComponentState; Refresh-ReportState }
        } catch {
            Set-Label $RunValue "Blad GUI" $bad
            $Group=Get-NikioLogGroup $script:WorkerMode
            $script:LogBuffers[$Group]=Limit-NikioLog ($script:LogBuffers[$Group]+[Environment]::NewLine+$_.Exception.Message) 48000
            Render-Log
        }
    })
    $Form.Add_SizeChanged({ $MainTabs.MaxHeight = [Math]::Max(250,[Math]::Min(500,$Form.ActualHeight-260)) })
    $Form.Add_ContentRendered({
        if ($script:Started) { return }
        $script:Started=$true
        Refresh-BuildState; Refresh-ReleaseState; Refresh-ComponentState; Refresh-ReportState
        Render-Log; Invoke-ReporterTick; Start-Cycle; $Timer.Start()
    })
    $Form.Add_Closing({
        param($Sender,$Event)
        if ($script:Worker) {
            $Event.Cancel=$true; $script:Closing=$true; $script:Enabled=$false
            $Toggle.IsEnabled=$false; $Check.IsEnabled=$false; $RetryButton.IsEnabled=$false
            $ReleaseButton.IsEnabled=$false; $AuditButton.IsEnabled=$false; $SignedObsButton.IsEnabled=$false; $AndroidButton.IsEnabled=$false
            Set-Label $RunValue "Zamkniecie po cyklu" $warn
        } else { $Timer.Stop() }
    })
    [void]$Form.ShowDialog()
} catch {
    [void][Windows.MessageBox]::Show($_.Exception.Message,"NikioCam - blad buildera")
    $script:ExitCode=1
} finally {
    if ($Timer) { $Timer.Stop() }
    $GuiLock.Dispose()
}
exit $script:ExitCode
