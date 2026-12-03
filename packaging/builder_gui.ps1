param([switch]$Retry)
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
[System.Windows.Forms.Application]::EnableVisualStyles()
. (Join-Path $PSScriptRoot "builder_ui_policy.ps1")

$Repo = Split-Path -Parent $PSScriptRoot
$Release = Join-Path $Repo "release"
$WorkerPath = Join-Path $PSScriptRoot "watch_builder.ps1"
$PolicyPath = Join-Path $PSScriptRoot "builder_ui_policy.ps1"
$Exe = Join-Path $Repo "windows\receiver\dist\NikioCam\NikioCam.exe"
$StatePath = Join-Path $Release "builder-state.json"
$StdOut = Join-Path $Release "builder-ui.stdout.log"
$StdErr = Join-Path $Release "builder-ui.stderr.log"
$PowerShell = Join-Path $PSHOME "powershell.exe"
New-Item -ItemType Directory -Force -Path $Release | Out-Null
try {
    $GuiLock = [IO.File]::Open((Join-Path $Release "builder-gui.lock"), "OpenOrCreate", "ReadWrite", "None")
} catch {
    [void][Windows.Forms.MessageBox]::Show("Builder jest juz uruchomiony w tym katalogu.", "NikioCam")
    exit 2
}

$script:Clock = [Diagnostics.Stopwatch]::StartNew()
$script:Deadline = 0.0
$script:Worker = $null
$script:WorkerMode = "DEV"
$script:Enabled = $true
$script:RetryNext = [bool]$Retry
$script:Closing = $false
$script:ReloadPending = $false
$script:ExitCode = 0
$script:History = ""
$script:LastOutputKey = ""
$script:UiHash = (Get-FileHash -LiteralPath $PSCommandPath).Hash
$script:PolicyHash = (Get-FileHash -LiteralPath $PolicyPath).Hash
$script:GuiPath = $PSCommandPath
$bg = [Drawing.Color]::FromArgb(18,24,34)
$panel = [Drawing.Color]::FromArgb(29,39,53)
$fg = [Drawing.Color]::FromArgb(232,239,248)
$muted = [Drawing.Color]::FromArgb(159,177,198)
$accent = [Drawing.Color]::FromArgb(69,131,211)
$good = [Drawing.Color]::FromArgb(105,211,158)
$warn = [Drawing.Color]::FromArgb(245,186,101)
$bad = [Drawing.Color]::FromArgb(246,127,132)

function New-Label([string]$Text, [int]$Size, [Drawing.Color]$Color, [bool]$Bold = $false) {
    $l = New-Object Windows.Forms.Label
    $l.Text = $Text
    $l.ForeColor = $Color
    $l.Dock = "Fill"
    $style = if ($Bold) { [Drawing.FontStyle]::Bold } else { [Drawing.FontStyle]::Regular }
    $l.Font = [Drawing.Font]::new("Segoe UI", $Size, $style)
    $l.AutoEllipsis = $true
    $l.TextAlign = "MiddleLeft"
    return $l
}
function New-Button([string]$Text, [int]$Width, [bool]$Primary = $false) {
    $b = New-Object Windows.Forms.Button
    $b.Text = $Text
    $b.Width = $Width
    $b.Height = 36
    $b.Margin = [Windows.Forms.Padding]::new(0,0,8,0)
    $b.FlatStyle = "Flat"
    $b.FlatAppearance.BorderSize = 0
    $b.BackColor = if ($Primary) { $accent } else { $panel }
    $b.ForeColor = $fg
    $b.Font = [Drawing.Font]::new("Segoe UI", 10)
    $b.UseVisualStyleBackColor = $false
    return $b
}
function Add-Card($Parent, [int]$Column, [string]$Heading) {
    $card = New-Object Windows.Forms.TableLayoutPanel
    $card.Dock = "Fill"
    $card.RowCount = 2
    $card.ColumnCount = 1
    $card.Padding = [Windows.Forms.Padding]::new(12)
    $card.Margin = [Windows.Forms.Padding]::new(0,0,10,0)
    $card.BackColor = $panel
    [void]$card.RowStyles.Add([Windows.Forms.RowStyle]::new("Absolute", 23))
    [void]$card.RowStyles.Add([Windows.Forms.RowStyle]::new("Percent", 100))
    $card.Controls.Add((New-Label $Heading 10 $muted),0,0)
    $value = New-Label "-" 15 $fg $true
    $card.Controls.Add($value,0,1)
    $Parent.Controls.Add($card,$Column,0)
    return $value
}
function Set-Label($Label, [string]$Text, [Drawing.Color]$Color) {
    if ($Label.Text -ne $Text) { $Label.Text = $Text }
    if ($Label.ForeColor -ne $Color) { $Label.ForeColor = $Color }
}
function Read-Tail([string]$Path) {
    if (-not (Test-Path -LiteralPath $Path)) { return "" }
    $stream = $null
    $reader = $null
    try {
        $share = [IO.FileShare]::ReadWrite -bor [IO.FileShare]::Delete
        $stream = [IO.File]::Open($Path, "Open", "Read", $share)
        [void]$stream.Seek([Math]::Max(0,$stream.Length-49152),[IO.SeekOrigin]::Begin)
        $reader = [IO.StreamReader]::new($stream,[Text.Encoding]::UTF8,$true,4096,$false)
        $buffer = New-Object char[] 49152
        $length = $reader.ReadBlock($buffer, 0, $buffer.Length)
        return [string]::new($buffer, 0, $length)
    } catch [IO.IOException] {
        return ""
    } finally {
        if ($reader) { $reader.Dispose() } elseif ($stream) { $stream.Dispose() }
    }
}
function Refresh-Log([switch]$Force) {
    $parts = foreach ($path in @($StdOut,$StdErr)) {
        $item = Get-Item -LiteralPath $path -ErrorAction SilentlyContinue
        if ($item) { "$($item.Length):$($item.LastWriteTimeUtc.Ticks)" } else { "-" }
    }
    $key = $parts -join "|"
    if (-not $Force -and $key -eq $script:LastOutputKey) { return }
    $script:LastOutputKey = $key
    $current = (Read-Tail $StdOut) + (Read-Tail $StdErr)
    $text = Limit-NikioLog ($script:History + $current)
    if ($Log.Text -ne $text) {
        $Log.Text = $text
        $Log.SelectionStart = $Log.TextLength
        $Log.ScrollToCaret()
    }
}
function Refresh-ReportState {
    if (-not (Test-Path -LiteralPath (Join-Path $Release "reporting.enabled"))) {
        Set-Label $ReportValue "Wylaczone" $muted
        return
    }
    $status = ""
    try { $status = (Get-Content -Raw -LiteralPath (Join-Path $Release "report-status.txt") -ErrorAction Stop).Trim() } catch {}
    switch ($status) {
        "up_to_date" { Set-Label $ReportValue "Aktualne" $good }
        "pending" { Set-Label $ReportValue "Kolejka raportow" $warn }
        "issue_lookup_limit" { Set-Label $ReportValue "Limit Issues" $warn }
        "private_required" { Set-Label $ReportValue "Wymagane private" $warn }
        "auth_required" { Set-Label $ReportValue "Brak uprawnien" $warn }
        "network_error" { Set-Label $ReportValue "Offline" $warn }
        "report_error" { Set-Label $ReportValue "Blad raportu" $bad }
        "duplicate_issue" { Set-Label $ReportValue "Duplikat Issues" $warn }
        default { Set-Label $ReportValue "Oczekiwanie" $muted }
    }
}
function Refresh-BuildState {
    Refresh-ReportState
    Refresh-ComponentState
    $state = $null
    try {
        if (Test-Path -LiteralPath $StatePath) {
            $state = Get-Content -Raw -LiteralPath $StatePath | ConvertFrom-Json
        }
    } catch { Set-Label $BuildValue "Blad stanu" $bad; return }
    $kind = Get-NikioBuildStatus $state (Test-Path -LiteralPath $Exe)
    $sha = ""
    if ($state -and $state.sha -match '^[0-9a-f]{40}$') { $sha = " | " + $state.sha.Substring(0,8) }
    switch ($kind) {
        "SUCCESS" { Set-Label $BuildValue ("OK" + $sha) $good }
        "FAILED" { Set-Label $BuildValue ("Blad " + $state.exit_code + $sha) $bad }
        "ATTEMPTED" { Set-Label $BuildValue ("Rozpoczety" + $sha) $warn }
        "DEFERRED" { Set-Label $BuildValue "Odroczony" $warn }
        "MISSING" { Set-Label $BuildValue "Brak EXE" $warn }
        "NONE" { Set-Label $BuildValue "Brak historii" $muted }
        default { Set-Label $BuildValue "Nieznany stan" $warn }
    }
    $AndroidButton.Enabled = (-not $script:Worker -and -not $script:Closing -and -not $script:ReloadPending -and $kind -eq "SUCCESS")
    $ReleaseButton.Enabled = (-not $script:Worker -and -not $script:Closing -and -not $script:ReloadPending)
    $RetryButton.Enabled = (-not $script:Worker -and -not $script:Closing -and $kind -in @("FAILED","ATTEMPTED"))
    $OpenButton.Enabled = (-not $script:Worker -and -not $script:Closing -and (Test-Path -LiteralPath $Exe))
}
function Refresh-ComponentState {
    foreach ($item in @(@{name="android";label=$AndroidValue;button=$AutoAndroidButton},@{name="obs";label=$ObsValue;button=$AutoObsButton})) {
        $enabled = Test-Path -LiteralPath (Join-Path $Release ($item.name + "-auto.enabled"))
        $item.button.Text = $item.name.ToUpper() + " AUTO: " + $(if ($enabled) { "ON" } else { "OFF" })
        try {
            $s = Get-Content -Raw -LiteralPath (Join-Path $Release ("deploy-" + $item.name + ".json")) -ErrorAction Stop | ConvertFrom-Json
            $suffix = if ($s.sha -match '^[0-9a-f]{40}
    try {
        $report = Get-Content -Raw -LiteralPath (Join-Path $Release "report-RELEASE.json") -ErrorAction Stop | ConvertFrom-Json
        switch ($report.result) {
            "failed" { Set-Label $ReleaseValue "Blad" $bad }
            "incomplete" { Set-Label $ReleaseValue "Niepelny" $warn }
            "success" { Set-Label $ReleaseValue "OK (raport)" $good }
            default { Set-Label $ReleaseValue "-" $muted }
        }
    } catch { Set-Label $ReleaseValue "-" $muted }
}
function Start-ReleaseCandidate {
    if ($script:Worker -or $script:Closing -or $script:ReloadPending) { return }
    $path = Join-Path $PSScriptRoot "build_release_candidate.ps1"
    if ([Windows.Forms.MessageBox]::Show("Przygotowac lokalny ZIP kandydata z aktualnego DEV? Bez publikacji, APK debug.", "NikioCam RELEASE", "YesNo") -ne "Yes") { return }
    $script:History = Limit-NikioLog ($Log.Text + "`r`n--- RELEASE CANDIDATE ---`r`n")
    $script:LastOutputKey = ""
    $arg = '-NoProfile -NonInteractive -ExecutionPolicy Bypass -File "' + $path + '"'
    try {
        $script:Worker = Start-Process -FilePath $PowerShell -ArgumentList $arg -WorkingDirectory $Repo -WindowStyle Hidden -RedirectStandardOutput $StdOut -RedirectStandardError $StdErr -PassThru
        $script:WorkerMode = "RELEASE"
        Set-Label $RunValue "RELEASE" $accent
        Set-Label $ReleaseValue "Budowanie" $accent
        Set-Label $TimeValue "W toku..." $muted
        $AndroidButton.Enabled = $false
        $ReleaseButton.Enabled = $false
        $RetryButton.Enabled = $false
        $OpenButton.Enabled = $false
    } catch {
        $script:Worker = $null
        Set-Label $ReleaseValue "Blad startu" $bad
    }
}
function Start-Component([string]$Component,[switch]$Recover) {
    if ($script:Worker -or $script:Closing -or $script:ReloadPending) { return }
    $message = if ($Recover) { "Zamknij OBS i odbiornik. Upewnij sie, ze nie trwa instalacja APK ani inna aktualizacja. Wykonac odzyskiwanie $Component? AUTO zostanie wylaczone. OBS: wznow przerwane odzyskiwanie lub zamien aktualna wtyczke z poprzednia." }
        elseif ($Component -eq "android") { "Zatrzymaj kamere i zamknij odbiornik. Zainstalowac zweryfikowany APK USB?" }
        else { "Zamknij OBS i odbiornik. Zbudowac i zainstalowac wtyczke OBS z kopia poprzedniej?" }
    if ([Windows.Forms.MessageBox]::Show($message,"NikioCam","YesNo") -ne "Yes") { return }
    $path = Join-Path $PSScriptRoot "deploy_component.ps1"
    $script:History = Limit-NikioLog ($Log.Text + "`r`n--- " + $Component + " ---`r`n")
    $script:LastOutputKey = ""
    $arg = '-NoProfile -NonInteractive -ExecutionPolicy Bypass -File "' + $path + '" -Component ' + $Component
    if ($Recover) { $arg += " -Recover" }
    try {
        $script:Worker = Start-Process -FilePath $PowerShell -ArgumentList $arg -WorkingDirectory $Repo -WindowStyle Hidden -RedirectStandardOutput $StdOut -RedirectStandardError $StdErr -PassThru
        $script:WorkerMode = $Component.ToUpper()
        Set-Label $RunValue $script:WorkerMode $accent
        Set-Label $TimeValue "W toku..." $muted
        $AndroidButton.Enabled = $false
        $ReleaseButton.Enabled = $false
        $RetryButton.Enabled = $false
        $OpenButton.Enabled = $false
    } catch { $script:Worker = $null; Set-Label $RunValue "Blad startu" $bad }
}
function Start-Cycle {
    if ($script:Worker -or -not $script:Enabled -or $script:Closing) { return }
    if ($script:ReloadPending) {
        $script:ExitCode = 76
        $Form.Close()
        return
    }
    $script:History = Limit-NikioLog ($Log.Text + "`r`n--- " + (Get-Date -Format "HH:mm:ss") + " ---`r`n")
    $script:LastOutputKey = ""
    $arg = '-NoProfile -NonInteractive -ExecutionPolicy Bypass -File "' + $WorkerPath + '" -Once'
    if ($script:RetryNext) { $arg += " -Retry" }
    try {
        $script:Worker = Start-Process -FilePath $PowerShell -ArgumentList $arg -WorkingDirectory $Repo -WindowStyle Hidden -RedirectStandardOutput $StdOut -RedirectStandardError $StdErr -PassThru
        $script:WorkerMode = "DEV"
        $AndroidButton.Enabled = $false
        $ReleaseButton.Enabled = $false
        Set-Label $RunValue "Praca w tle" $accent
        Set-Label $TimeValue "W toku..." $muted
        $RetryButton.Enabled = $false
        $OpenButton.Enabled = $false
    } catch {
        $script:Worker = $null
        $script:History = Limit-NikioLog ($script:History + $_.Exception.Message + "`r`n")
        $Log.Text = $script:History
        Set-Label $RunValue "Blad uruchomienia" $bad
        $script:Deadline = $script:Clock.Elapsed.TotalSeconds + 30
    }
}
function Complete-Cycle {
    $script:Worker.WaitForExit()
    $code = $script:Worker.ExitCode
    Refresh-Log -Force
    $script:History = Limit-NikioLog ($Log.Text + "`r`nKod cyklu: $code`r`n")
    $Log.Text = $script:History
    $script:Worker.Dispose()
    $script:Worker = $null
    if ($script:WorkerMode -eq "DEV" -and $code -ne 75) { $script:RetryNext = $false }
    if ($script:WorkerMode -eq "RELEASE") {
        switch ($code) {
            0 { Set-Label $ReleaseValue "Kandydat ZIP" $warn }
            75 { Set-Label $ReleaseValue "Odroczony" $warn }
            default { Set-Label $ReleaseValue "Blad" $bad }
        }
    }
    switch (Get-NikioCycleStatus $code) {
        "OK" { Set-Label $RunValue "Oczekiwanie" $good }
        "DEFERRED" { Set-Label $RunValue "Odroczono" $warn }
        default { Set-Label $RunValue "Blad cyklu" $bad }
    }
    Refresh-BuildState
    $script:Deadline = $script:Clock.Elapsed.TotalSeconds + 30
    try {
        if ((Get-FileHash -LiteralPath $script:GuiPath).Hash -ne $script:UiHash -or
            (Get-FileHash -LiteralPath $PolicyPath).Hash -ne $script:PolicyHash) {
            $script:ReloadPending = $true
        }
    } catch { Set-Label $RunValue "Blad odczytu GUI" $bad }
    if ($script:Closing) { $Form.Close(); return }
    if ($script:ReloadPending -and $script:Enabled) { $script:ExitCode = 76; $Form.Close(); return }
    if (-not $script:Enabled) { Set-Label $RunValue "Wstrzymano" $warn; Set-Label $TimeValue "-" $muted }
    else { Set-Label $TimeValue "00:30" $fg }
}

try {
    $Form = New-Object Windows.Forms.Form
    $Form.Text = "BUILDER (NikioCam)"
    $Form.Size = [Drawing.Size]::new(1000,680)
    $Form.MinimumSize = [Drawing.Size]::new(900,580)
    $Form.StartPosition = "CenterScreen"
    $Form.BackColor = $bg
    $Form.ForeColor = $fg
    $Form.AutoScaleMode = "Dpi"
    $root = New-Object Windows.Forms.TableLayoutPanel
    $root.Dock = "Fill"
    $root.BackColor = $bg
    $root.Padding = [Windows.Forms.Padding]::new(20)
    $root.ColumnCount = 1
    $root.RowCount = 5
    foreach ($height in @(68,92,112)) { [void]$root.RowStyles.Add([Windows.Forms.RowStyle]::new("Absolute",$height)) }
    [void]$root.RowStyles.Add([Windows.Forms.RowStyle]::new("Percent",100))
    [void]$root.RowStyles.Add([Windows.Forms.RowStyle]::new("Absolute",44))
    $Form.Controls.Add($root)

    $header = New-Object Windows.Forms.TableLayoutPanel
    $header.Dock = "Fill"; $header.RowCount = 2; $header.ColumnCount = 1
    [void]$header.RowStyles.Add([Windows.Forms.RowStyle]::new("Absolute",38))
    [void]$header.RowStyles.Add([Windows.Forms.RowStyle]::new("Percent",100))
    $header.Controls.Add((New-Label "NikioCam  /  BUILDER" 23 $fg $true),0,0)
    $header.Controls.Add((New-Label "Lokalna kompilacja Android + Windows  |  GitHub main  |  bez GitHub Actions" 10 $muted),0,1)
    $root.Controls.Add($header,0,0)

    $cards = New-Object Windows.Forms.TableLayoutPanel
    $cards.Dock = "Fill"; $cards.ColumnCount = 7; $cards.RowCount = 1
    foreach ($i in 1..7) { [void]$cards.ColumnStyles.Add([Windows.Forms.ColumnStyle]::new("Percent", (100.0/7))) }
    $RunValue = Add-Card $cards 0 "STATUS BUILDERA"
    $TimeValue = Add-Card $cards 1 "NASTEPNE SPRAWDZENIE"
    $BuildValue = Add-Card $cards 2 "OSTATNI BUILD"
    $ReportValue = Add-Card $cards 3 "RAPORTY GITHUB"
    $ReleaseValue = Add-Card $cards 4 "RELEASE"
    $AndroidValue = Add-Card $cards 5 "ANDROID USB"
    $ObsValue = Add-Card $cards 6 "OBS"
    $root.Controls.Add($cards,0,1)

    $actions = New-Object Windows.Forms.FlowLayoutPanel
    $actions.Dock = "Fill"; $actions.WrapContents = $true; $actions.AutoScroll = $true
    $actions.Padding = [Windows.Forms.Padding]::new(0,8,0,0)
    $Toggle = New-Button "Wstrzymaj" 120 $true
    $Check = New-Button "Sprawdz teraz" 136
    $RetryButton = New-Button "Ponow build" 125
    $OpenButton = New-Button "Otworz NikioCam" 155
    $FolderButton = New-Button "Logi / release" 135
    $ReportButton = New-Button "Raporty: wlacz/wylacz" 180
    $ReleaseButton = New-Button "Kandydat RELEASE" 175
    $AndroidButton = New-Button "Aktualizuj Android USB" 185
    $AutoAndroidButton = New-Button "Auto Android: wlacz/wylacz" 205
    $ObsButton = New-Button "Aktualizuj OBS" 145
    $AutoObsButton = New-Button "OBS AUTO: OFF" 145
    $RecoverAndroidButton = New-Button "Odblokuj Android" 155
    $RecoverObsButton = New-Button "Cofnij / odzyskaj OBS" 185
    foreach ($b in @($Toggle,$Check,$RetryButton,$AndroidButton,$AutoAndroidButton,$ObsButton,$AutoObsButton,$RecoverAndroidButton,$RecoverObsButton,$OpenButton,$FolderButton,$ReportButton,$ReleaseButton)) { $actions.Controls.Add($b) }
    $root.Controls.Add($actions,0,2)

    $Log = New-Object Windows.Forms.TextBox
    $Log.Multiline = $true; $Log.ReadOnly = $true; $Log.WordWrap = $false
    $Log.ScrollBars = "Both"; $Log.Dock = "Fill"
    $Log.BackColor = [Drawing.Color]::FromArgb(12,17,25)
    $Log.ForeColor = $fg; $Log.BorderStyle = "FixedSingle"
    $Log.Font = [Drawing.Font]::new("Consolas",10)
    $Log.Text = "Log lokalnego buildera. Pelne transkrypcje build-*.log pozostaja w release.`r`n"
    $root.Controls.Add($Log,0,3)

    $footer = New-Object Windows.Forms.FlowLayoutPanel
    $footer.Dock = "Fill"; $footer.WrapContents = $false
    $footer.Padding = [Windows.Forms.Padding]::new(0,6,0,0)
    $support = New-Button "Wesprzyj Nikio" 145
    $site = New-Button "nikio.pl" 100
    $footer.Controls.Add($support); $footer.Controls.Add($site)
    $footer.Controls.Add((New-Label "TikTok @nikio1337  |  YouTube @nikiogaming" 10 $muted))
    $footer.Controls[$footer.Controls.Count-1].AutoSize = $true
    $root.Controls.Add($footer,0,4)

    $AndroidButton.Add_Click({ Start-Component "android" })
    $ObsButton.Add_Click({ Start-Component "obs" })
    $RecoverAndroidButton.Add_Click({ Start-Component "android" -Recover })
    $RecoverObsButton.Add_Click({ Start-Component "obs" -Recover })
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
    $ReleaseButton.Add_Click({ Start-ReleaseCandidate })
    $ReportButton.Add_Click({
        $consent = Join-Path $Release "reporting.enabled"
        if (Test-Path -LiteralPath $consent) { Remove-Item -LiteralPath $consent -Force }
        elseif ([Windows.Forms.MessageBox]::Show("Zezwolic na wysylke ograniczonych raportow do prywatnego repozytorium NikioCam? Publiczne repozytorium blokuje wysylke.", "NikioCam", "YesNo") -eq "Yes") {
            New-Item -ItemType File -Path $consent -Force | Out-Null
        }
        Refresh-ReportState
    })
    $Toggle.Add_Click({
        $script:Enabled = -not $script:Enabled
        if ($script:Enabled) {
            $Toggle.Text = "Wstrzymaj"
            if (-not $script:Worker) { $script:Deadline = 0; Start-Cycle }
        } else {
            $Toggle.Text = "Wznow"
            if ($script:Worker) { Set-Label $RunValue "Wstrzymanie po cyklu" $warn }
            else { Set-Label $RunValue "Wstrzymano" $warn; Set-Label $TimeValue "-" $muted }
        }
    })
    $Check.Add_Click({ if ($script:Enabled -and -not $script:Worker) { Start-Cycle } })
    $RetryButton.Add_Click({
        if (-not $script:Worker -and -not $script:Closing) {
            $script:RetryNext = $true; $script:Enabled = $true; $Toggle.Text = "Wstrzymaj"; Start-Cycle
        }
    })
    $OpenButton.Add_Click({
        if (-not $script:Worker -and (Test-Path -LiteralPath $Exe)) {
            try { Start-Process -FilePath $Exe -WorkingDirectory (Split-Path -Parent $Exe) }
            catch { [void][Windows.Forms.MessageBox]::Show($_.Exception.Message,"NikioCam") }
        }
    })
    $FolderButton.Add_Click({ Start-Process explorer.exe -ArgumentList ('"' + $Release + '"') })
    $support.Add_Click({ Start-Process "https://tipply.pl/@nikio" })
    $site.Add_Click({ Start-Process "https://nikio.pl" })

    $Timer = New-Object Windows.Forms.Timer
    $Timer.Interval = 1000
    $Timer.Add_Tick({
        try {
            if ($script:Worker) {
                Refresh-Log
                if ($script:Worker.HasExited) { Complete-Cycle }
            } elseif ($script:Enabled -and -not $script:Closing) {
                $remaining = Get-NikioCountdown $script:Clock.Elapsed.TotalSeconds $script:Deadline
                Set-Label $TimeValue ("00:{0:00}" -f $remaining) $fg
                if ($remaining -eq 0) { Start-Cycle }
            }
            $idle = (-not $script:Worker -and -not $script:Closing -and -not $script:ReloadPending)
            foreach ($b in @($ObsButton,$AutoObsButton,$AutoAndroidButton,$RecoverAndroidButton,$RecoverObsButton)) { $b.Enabled = $idle }
            $Check.Enabled = ($script:Enabled -and $idle)
        } catch {
            Set-Label $RunValue "Blad GUI" $bad
            $script:History = Limit-NikioLog ($Log.Text + "`r`n" + $_.Exception.Message)
            $Log.Text = $script:History
        }
    })
    $Form.Add_Shown({ Refresh-BuildState; Refresh-ReleaseState; Start-Cycle; $Timer.Start() })
    $Form.Add_FormClosing({
        param($sender,$event)
        if ($script:Worker) {
            $event.Cancel = $true
            $script:Closing = $true; $script:Enabled = $false
            $Toggle.Enabled = $false; $Check.Enabled = $false; $RetryButton.Enabled = $false; $ReleaseButton.Enabled = $false; $AndroidButton.Enabled = $false
            Set-Label $RunValue "Zamkniecie po cyklu" $warn
        } else { $Timer.Stop() }
    })
    [Windows.Forms.Application]::Run($Form)
} catch {
    [void][Windows.Forms.MessageBox]::Show($_.Exception.Message,"NikioCam - blad buildera")
    $script:ExitCode = 1
} finally {
    if ($Timer) { $Timer.Dispose() }
    if ($Form) { $Form.Dispose() }
    $GuiLock.Dispose()
}
exit $script:ExitCode
) { " | " + $s.sha.Substring(0,7) } else { "" }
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
function Refresh-ReleaseState {
    try {
        $report = Get-Content -Raw -LiteralPath (Join-Path $Release "report-RELEASE.json") -ErrorAction Stop | ConvertFrom-Json
        switch ($report.result) {
            "failed" { Set-Label $ReleaseValue "Blad" $bad }
            "incomplete" { Set-Label $ReleaseValue "Niepelny" $warn }
            "success" { Set-Label $ReleaseValue "OK (raport)" $good }
            default { Set-Label $ReleaseValue "-" $muted }
        }
    } catch { Set-Label $ReleaseValue "-" $muted }
}
function Start-ReleaseCandidate {
    if ($script:Worker -or $script:Closing -or $script:ReloadPending) { return }
    $path = Join-Path $PSScriptRoot "build_release_candidate.ps1"
    if ([Windows.Forms.MessageBox]::Show("Przygotowac lokalny ZIP kandydata z aktualnego DEV? Bez publikacji, APK debug.", "NikioCam RELEASE", "YesNo") -ne "Yes") { return }
    $script:History = Limit-NikioLog ($Log.Text + "`r`n--- RELEASE CANDIDATE ---`r`n")
    $script:LastOutputKey = ""
    $arg = '-NoProfile -NonInteractive -ExecutionPolicy Bypass -File "' + $path + '"'
    try {
        $script:Worker = Start-Process -FilePath $PowerShell -ArgumentList $arg -WorkingDirectory $Repo -WindowStyle Hidden -RedirectStandardOutput $StdOut -RedirectStandardError $StdErr -PassThru
        $script:WorkerMode = "RELEASE"
        Set-Label $RunValue "RELEASE" $accent
        Set-Label $ReleaseValue "Budowanie" $accent
        Set-Label $TimeValue "W toku..." $muted
        $AndroidButton.Enabled = $false
        $ReleaseButton.Enabled = $false
        $RetryButton.Enabled = $false
        $OpenButton.Enabled = $false
    } catch {
        $script:Worker = $null
        Set-Label $ReleaseValue "Blad startu" $bad
    }
}
function Start-AndroidUpdate {
    if ($script:Worker -or $script:Closing -or $script:ReloadPending) { return }
    $path = Join-Path $PSScriptRoot "deploy_android.ps1"
    if ([Windows.Forms.MessageBox]::Show("Zatrzymaj kamere na telefonie i zamknij odbiornik. Zainstalowac zweryfikowany APK DEV przez USB? Nie uruchamiaj kamery do konca operacji.", "NikioCam Android", "YesNo") -ne "Yes") { return }
    $script:History = Limit-NikioLog ($Log.Text + "`r`n--- ANDROID UPDATE ---`r`n")
    $script:LastOutputKey = ""
    $arg = '-NoProfile -NonInteractive -ExecutionPolicy Bypass -File "' + $path + '"'
    try {
        $script:Worker = Start-Process -FilePath $PowerShell -ArgumentList $arg -WorkingDirectory $Repo -WindowStyle Hidden -RedirectStandardOutput $StdOut -RedirectStandardError $StdErr -PassThru
        $script:WorkerMode = "ANDROID"
        Set-Label $RunValue "Android USB" $accent
        Set-Label $TimeValue "W toku..." $muted
        $AndroidButton.Enabled = $false
        $ReleaseButton.Enabled = $false
        $RetryButton.Enabled = $false
        $OpenButton.Enabled = $false
    } catch {
        $script:Worker = $null
        Set-Label $RunValue "Blad startu Android" $bad
    }
}
function Start-Cycle {
    if ($script:Worker -or -not $script:Enabled -or $script:Closing) { return }
    if ($script:ReloadPending) {
        $script:ExitCode = 76
        $Form.Close()
        return
    }
    $script:History = Limit-NikioLog ($Log.Text + "`r`n--- " + (Get-Date -Format "HH:mm:ss") + " ---`r`n")
    $script:LastOutputKey = ""
    $arg = '-NoProfile -NonInteractive -ExecutionPolicy Bypass -File "' + $WorkerPath + '" -Once'
    if ($script:RetryNext) { $arg += " -Retry" }
    try {
        $script:Worker = Start-Process -FilePath $PowerShell -ArgumentList $arg -WorkingDirectory $Repo -WindowStyle Hidden -RedirectStandardOutput $StdOut -RedirectStandardError $StdErr -PassThru
        $script:WorkerMode = "DEV"
        $AndroidButton.Enabled = $false
        $ReleaseButton.Enabled = $false
        Set-Label $RunValue "Praca w tle" $accent
        Set-Label $TimeValue "W toku..." $muted
        $RetryButton.Enabled = $false
        $OpenButton.Enabled = $false
    } catch {
        $script:Worker = $null
        $script:History = Limit-NikioLog ($script:History + $_.Exception.Message + "`r`n")
        $Log.Text = $script:History
        Set-Label $RunValue "Blad uruchomienia" $bad
        $script:Deadline = $script:Clock.Elapsed.TotalSeconds + 30
    }
}
function Complete-Cycle {
    $script:Worker.WaitForExit()
    $code = $script:Worker.ExitCode
    Refresh-Log -Force
    $script:History = Limit-NikioLog ($Log.Text + "`r`nKod cyklu: $code`r`n")
    $Log.Text = $script:History
    $script:Worker.Dispose()
    $script:Worker = $null
    if ($script:WorkerMode -eq "DEV" -and $code -ne 75) { $script:RetryNext = $false }
    if ($script:WorkerMode -eq "RELEASE") {
        switch ($code) {
            0 { Set-Label $ReleaseValue "Kandydat ZIP" $warn }
            75 { Set-Label $ReleaseValue "Odroczony" $warn }
            default { Set-Label $ReleaseValue "Blad" $bad }
        }
    }
    switch (Get-NikioCycleStatus $code) {
        "OK" { Set-Label $RunValue "Oczekiwanie" $good }
        "DEFERRED" { Set-Label $RunValue "Odroczono" $warn }
        default { Set-Label $RunValue "Blad cyklu" $bad }
    }
    Refresh-BuildState
    $script:Deadline = $script:Clock.Elapsed.TotalSeconds + 30
    try {
        if ((Get-FileHash -LiteralPath $script:GuiPath).Hash -ne $script:UiHash -or
            (Get-FileHash -LiteralPath $PolicyPath).Hash -ne $script:PolicyHash) {
            $script:ReloadPending = $true
        }
    } catch { Set-Label $RunValue "Blad odczytu GUI" $bad }
    if ($script:Closing) { $Form.Close(); return }
    if ($script:ReloadPending -and $script:Enabled) { $script:ExitCode = 76; $Form.Close(); return }
    if (-not $script:Enabled) { Set-Label $RunValue "Wstrzymano" $warn; Set-Label $TimeValue "-" $muted }
    else { Set-Label $TimeValue "00:30" $fg }
}

try {
    $Form = New-Object Windows.Forms.Form
    $Form.Text = "BUILDER (NikioCam)"
    $Form.Size = [Drawing.Size]::new(1000,680)
    $Form.MinimumSize = [Drawing.Size]::new(900,580)
    $Form.StartPosition = "CenterScreen"
    $Form.BackColor = $bg
    $Form.ForeColor = $fg
    $Form.AutoScaleMode = "Dpi"
    $root = New-Object Windows.Forms.TableLayoutPanel
    $root.Dock = "Fill"
    $root.BackColor = $bg
    $root.Padding = [Windows.Forms.Padding]::new(20)
    $root.ColumnCount = 1
    $root.RowCount = 5
    foreach ($height in @(68,92,50)) { [void]$root.RowStyles.Add([Windows.Forms.RowStyle]::new("Absolute",$height)) }
    [void]$root.RowStyles.Add([Windows.Forms.RowStyle]::new("Percent",100))
    [void]$root.RowStyles.Add([Windows.Forms.RowStyle]::new("Absolute",44))
    $Form.Controls.Add($root)

    $header = New-Object Windows.Forms.TableLayoutPanel
    $header.Dock = "Fill"; $header.RowCount = 2; $header.ColumnCount = 1
    [void]$header.RowStyles.Add([Windows.Forms.RowStyle]::new("Absolute",38))
    [void]$header.RowStyles.Add([Windows.Forms.RowStyle]::new("Percent",100))
    $header.Controls.Add((New-Label "NikioCam  /  BUILDER" 23 $fg $true),0,0)
    $header.Controls.Add((New-Label "Lokalna kompilacja Android + Windows  |  GitHub main  |  bez GitHub Actions" 10 $muted),0,1)
    $root.Controls.Add($header,0,0)

    $cards = New-Object Windows.Forms.TableLayoutPanel
    $cards.Dock = "Fill"; $cards.ColumnCount = 5; $cards.RowCount = 1
    foreach ($i in 1..5) { [void]$cards.ColumnStyles.Add([Windows.Forms.ColumnStyle]::new("Percent",20)) }
    $RunValue = Add-Card $cards 0 "STATUS BUILDERA"
    $TimeValue = Add-Card $cards 1 "NASTEPNE SPRAWDZENIE"
    $BuildValue = Add-Card $cards 2 "OSTATNI BUILD"
    $ReportValue = Add-Card $cards 3 "RAPORTY GITHUB"
    $ReleaseValue = Add-Card $cards 4 "RELEASE"
    $root.Controls.Add($cards,0,1)

    $actions = New-Object Windows.Forms.FlowLayoutPanel
    $actions.Dock = "Fill"; $actions.WrapContents = $false; $actions.AutoScroll = $true
    $actions.Padding = [Windows.Forms.Padding]::new(0,8,0,0)
    $Toggle = New-Button "Wstrzymaj" 120 $true
    $Check = New-Button "Sprawdz teraz" 136
    $RetryButton = New-Button "Ponow build" 125
    $OpenButton = New-Button "Otworz NikioCam" 155
    $FolderButton = New-Button "Logi / release" 135
    $ReportButton = New-Button "Raporty: wlacz/wylacz" 180
    $ReleaseButton = New-Button "Kandydat RELEASE" 175
    $AndroidButton = New-Button "Aktualizuj Android USB" 185
    $AutoAndroidButton = New-Button "Auto Android: wlacz/wylacz" 205
    foreach ($b in @($Toggle,$Check,$RetryButton,$AndroidButton,$AutoAndroidButton,$OpenButton,$FolderButton,$ReportButton,$ReleaseButton)) { $actions.Controls.Add($b) }
    $root.Controls.Add($actions,0,2)

    $Log = New-Object Windows.Forms.TextBox
    $Log.Multiline = $true; $Log.ReadOnly = $true; $Log.WordWrap = $false
    $Log.ScrollBars = "Both"; $Log.Dock = "Fill"
    $Log.BackColor = [Drawing.Color]::FromArgb(12,17,25)
    $Log.ForeColor = $fg; $Log.BorderStyle = "FixedSingle"
    $Log.Font = [Drawing.Font]::new("Consolas",10)
    $Log.Text = "Log lokalnego buildera. Pelne transkrypcje build-*.log pozostaja w release.`r`n"
    $root.Controls.Add($Log,0,3)

    $footer = New-Object Windows.Forms.FlowLayoutPanel
    $footer.Dock = "Fill"; $footer.WrapContents = $false
    $footer.Padding = [Windows.Forms.Padding]::new(0,6,0,0)
    $support = New-Button "Wesprzyj Nikio" 145
    $site = New-Button "nikio.pl" 100
    $footer.Controls.Add($support); $footer.Controls.Add($site)
    $footer.Controls.Add((New-Label "TikTok @nikio1337  |  YouTube @nikiogaming" 10 $muted))
    $footer.Controls[$footer.Controls.Count-1].AutoSize = $true
    $root.Controls.Add($footer,0,4)

    $AndroidButton.Add_Click({ Start-AndroidUpdate })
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
            Remove-Item -LiteralPath (Join-Path $Release "android-auto-sha.txt") -ErrorAction SilentlyContinue
        }
    })
    $ReleaseButton.Add_Click({ Start-ReleaseCandidate })
    $ReportButton.Add_Click({
        $consent = Join-Path $Release "reporting.enabled"
        if (Test-Path -LiteralPath $consent) { Remove-Item -LiteralPath $consent -Force }
        elseif ([Windows.Forms.MessageBox]::Show("Zezwolic na wysylke ograniczonych raportow do prywatnego repozytorium NikioCam? Publiczne repozytorium blokuje wysylke.", "NikioCam", "YesNo") -eq "Yes") {
            New-Item -ItemType File -Path $consent -Force | Out-Null
        }
        Refresh-ReportState
    })
    $Toggle.Add_Click({
        $script:Enabled = -not $script:Enabled
        if ($script:Enabled) {
            $Toggle.Text = "Wstrzymaj"
            if (-not $script:Worker) { $script:Deadline = 0; Start-Cycle }
        } else {
            $Toggle.Text = "Wznow"
            if ($script:Worker) { Set-Label $RunValue "Wstrzymanie po cyklu" $warn }
            else { Set-Label $RunValue "Wstrzymano" $warn; Set-Label $TimeValue "-" $muted }
        }
    })
    $Check.Add_Click({ if ($script:Enabled -and -not $script:Worker) { Start-Cycle } })
    $RetryButton.Add_Click({
        if (-not $script:Worker -and -not $script:Closing) {
            $script:RetryNext = $true; $script:Enabled = $true; $Toggle.Text = "Wstrzymaj"; Start-Cycle
        }
    })
    $OpenButton.Add_Click({
        if (-not $script:Worker -and (Test-Path -LiteralPath $Exe)) {
            try { Start-Process -FilePath $Exe -WorkingDirectory (Split-Path -Parent $Exe) }
            catch { [void][Windows.Forms.MessageBox]::Show($_.Exception.Message,"NikioCam") }
        }
    })
    $FolderButton.Add_Click({ Start-Process explorer.exe -ArgumentList ('"' + $Release + '"') })
    $support.Add_Click({ Start-Process "https://tipply.pl/@nikio" })
    $site.Add_Click({ Start-Process "https://nikio.pl" })

    $Timer = New-Object Windows.Forms.Timer
    $Timer.Interval = 1000
    $Timer.Add_Tick({
        try {
            if ($script:Worker) {
                Refresh-Log
                if ($script:Worker.HasExited) { Complete-Cycle }
            } elseif ($script:Enabled -and -not $script:Closing) {
                $remaining = Get-NikioCountdown $script:Clock.Elapsed.TotalSeconds $script:Deadline
                Set-Label $TimeValue ("00:{0:00}" -f $remaining) $fg
                if ($remaining -eq 0) { Start-Cycle }
            }
            $Check.Enabled = ($script:Enabled -and -not $script:Worker -and -not $script:Closing)
        } catch {
            Set-Label $RunValue "Blad GUI" $bad
            $script:History = Limit-NikioLog ($Log.Text + "`r`n" + $_.Exception.Message)
            $Log.Text = $script:History
        }
    })
    $Form.Add_Shown({ Refresh-BuildState; Refresh-ReleaseState; Start-Cycle; $Timer.Start() })
    $Form.Add_FormClosing({
        param($sender,$event)
        if ($script:Worker) {
            $event.Cancel = $true
            $script:Closing = $true; $script:Enabled = $false
            $Toggle.Enabled = $false; $Check.Enabled = $false; $RetryButton.Enabled = $false; $ReleaseButton.Enabled = $false; $AndroidButton.Enabled = $false
            Set-Label $RunValue "Zamkniecie po cyklu" $warn
        } else { $Timer.Stop() }
    })
    [Windows.Forms.Application]::Run($Form)
} catch {
    [void][Windows.Forms.MessageBox]::Show($_.Exception.Message,"NikioCam - blad buildera")
    $script:ExitCode = 1
} finally {
    if ($Timer) { $Timer.Dispose() }
    if ($Form) { $Form.Dispose() }
    $GuiLock.Dispose()
}
exit $script:ExitCode
