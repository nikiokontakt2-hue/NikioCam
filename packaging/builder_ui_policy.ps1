# Pure helpers used by the WPF builder. No I/O or process creation.
function Get-NikioCountdown([double]$Now, [double]$Deadline) {
    return [int][Math]::Max(0, [Math]::Ceiling($Deadline - $Now))
}
function Get-NikioCycleStatus([int]$Code) {
    switch ($Code) {
        0 { return "OK" }
        75 { return "DEFERRED" }
        default { return "ERROR" }
    }
}
function Get-NikioBuildStatus($State, [bool]$ExeExists) {
    if (-not $State) { return "NONE" }
    switch ($State.status) {
        "success" { if ($ExeExists) { return "SUCCESS" }; return "MISSING" }
        "failed" { return "FAILED" }
        "attempting" { return "ATTEMPTED" }
        "deferred" { return "DEFERRED" }
        default { return "UNKNOWN" }
    }
}
function Limit-NikioLog([string]$Text, [int]$Limit = 24000) {
    if ($Limit -lt 1) { throw "Invalid log limit." }
    if ($Text.Length -le $Limit) { return $Text }
    return $Text.Substring($Text.Length - $Limit)
}

function Get-NikioLogGroup([string]$Mode) {
    if ($Mode -in @("DEV","AUTO","RELEASE")) { return $Mode }
    if ($Mode -eq "AUDIT") { return "RELEASE" }
    return "COMPONENTS"
}
function Get-NikioAutoEligibility($Dev,$Auto,[bool]$Enabled,[bool]$Retry,[string]$Target) {
    if (-not $Enabled -or -not $Dev -or $Dev.status -ne "success" -or $Dev.sha -cnotmatch '^[0-9a-f]{40}$' -or $Dev.sha -cne $Target) { return $false }
    if ($Retry) { return $true }
    return (-not $Auto -or $Auto.sha -cne $Target -or $Auto.status -eq "deferred")
}
function Get-NikioSuccessAge([string]$Raw,[datetimeoffset]$Now) {
    if (-not $Raw) { return "brak danych" }
    try { $When = [datetimeoffset]::Parse($Raw,[Globalization.CultureInfo]::InvariantCulture) } catch { return "brak danych" }
    if ($When -gt $Now) { return "sprawdz zegar" }
    $Span = $Now - $When
    $Parts = @()
    if ($Span.Days -gt 0) { $Parts += "$($Span.Days) d" }
    if ($Span.Hours -gt 0 -or $Parts.Count) { $Parts += "$($Span.Hours) h" }
    if ($Span.Minutes -gt 0 -or $Parts.Count) { $Parts += "$($Span.Minutes) min" }
    $Parts += "$($Span.Seconds) s"
    return (($Parts -join " ") + " temu")
}
function Get-NikioStage([string]$Text,[string]$Mode) {
    $Kind = if ($Mode -eq "DEV") { "DEV" } elseif ($Mode -in @("AUTO","RELEASE")) { "RELEASE" } else { return }
    $Matches = [regex]::Matches($Text,("NIKIO_STAGE " + $Kind + " ([1-6])/([56]) ([^\r\n]{1,100})"))
    if (-not $Matches.Count) { return }
    $Last = $Matches[$Matches.Count-1]
    $Number = [int]$Last.Groups[1].Value
    $Total = [int]$Last.Groups[2].Value
    if ($Number -gt $Total -or ($Kind -eq "DEV" -and $Total -ne 6) -or ($Kind -eq "RELEASE" -and $Total -ne 5)) { return }
    return @{number=$Number;total=$Total;name=$Last.Groups[3].Value}
}

function Get-NikioDevFailure($Report,[string]$Target) {
    if (-not $Report -or $Target -cnotmatch '^[0-9a-f]{40}$' -or $Report.sha -cne $Target -or $Report.result -ne "failed") { return "" }
    $Stage = [string]$Report.stage
    $Step = [string]$Report.diagnostic.step
    if ($Stage -cnotmatch '^[a-z-]{1,32}$' -or $Step -cnotmatch '^[a-z0-9_-]{1,64}$') { return "" }
    $Code = 0
    if (-not [int]::TryParse([string]$Report.code,[ref]$Code)) { return "" }
    return ("Blad DEV: " + $Stage + " / " + $Step + " (kod " + $Code + ")")
}
function Get-NikioCompletedDev($Receipt,$Manifest) {
    if (-not $Receipt -or -not $Manifest -or $Receipt.sha -cnotmatch '^[0-9a-f]{40}$' -or $Receipt.mode -ne "DEV" -or $Receipt.stage -ne "manifest" -or $Receipt.result -ne "success" -or $Receipt.code -ne 0) { return $false }
    return ($Manifest.git_head -ceq $Receipt.sha -and $Manifest.version -ceq $Receipt.version -and $Manifest.tracked_changes -is [bool] -and -not $Manifest.tracked_changes)
}

function Get-NikioCameraEligibility($Receipt,$Manifest,$Camera,[string]$Target,[bool]$Enabled,[bool]$Registered) {
    if (-not $Enabled -or -not (Get-NikioCompletedDev $Receipt $Manifest) -or $Receipt.sha -cne $Target) { return $false }
    if (-not $Camera -or $Camera.sha -cne $Target) { return $true }
    if ($Camera.status -eq "ready") { return (-not $Registered) }
    return ($Camera.status -in @("deferred","built"))
}

function Test-NikioCameraRegistration($Camera) {
    if (-not $Camera -or $Camera.dll_sha256 -cnotmatch '^[a-f0-9]{64}$') { return $false }
    try {
        $Id="{9BE4E87A-64FC-4C32-AF43-7921723D8C61}"
        $Server=(Get-Item -LiteralPath "HKLM:\SOFTWARE\Classes\CLSID\$Id\InprocServer32").GetValue("")
        $Device=Get-ItemProperty -LiteralPath "HKLM:\SOFTWARE\Classes\CLSID\{860BB310-5D01-11D0-BD3B-00A0C911CE86}\Instance\$Id"
        $Expected=Join-Path ([Environment]::GetFolderPath("ProgramFiles")) ("NikioCamVirtualCamera-"+$Camera.dll_sha256+"\NikioCamVirtualCamera.dll")
        return ($Server -ceq $Expected -and $Device.FriendlyName -ceq "NikioCam" -and (Test-Path -LiteralPath $Expected -PathType Leaf))
    } catch { return $false }
}
