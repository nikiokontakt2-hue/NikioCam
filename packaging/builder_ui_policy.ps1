# Pure helpers used by the WinForms builder. No I/O or process creation.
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
