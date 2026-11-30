# Local fixed-field reports. Reporting failures must never change a build result.
function Save-NikioReport([string]$Root, [ValidateSet("DEV","RELEASE")][string]$Mode,
    [string]$Sha, [string]$Version, [string]$Stage, [string]$Result, [int]$Code) {
    try {
        if ($Sha -cnotmatch '^[0-9a-f]{40}$' -or $Version -notmatch '^\d{1,3}\.\d{1,3}\.\d{1,3}(-nikio)?$') { return }
        if ($Stage -notin @("preflight","android","setup","windows","manifest","installer","distribution") -or
            $Result -notin @("success","failed","incomplete")) { return }
        $dir = Join-Path $Root "release"
        New-Item -ItemType Directory -Force -Path $dir | Out-Null
        $target = Join-Path $dir ("report-" + $Mode + ".json")
        $temp = "$target.tmp"
        $report = [ordered]@{mode=$Mode; sha=$Sha; version=$Version; stage=$Stage; result=$Result;
            code=$Code; utc=[DateTime]::UtcNow.ToString("yyyy-MM-ddTHH:mm:ssZ")}
        $report | ConvertTo-Json -Compress | Set-Content -Encoding UTF8 -LiteralPath $temp
        if (Test-Path -LiteralPath $target) { [IO.File]::Replace($temp,$target,$null) }
        else { [IO.File]::Move($temp,$target) }
        if ($Result -eq "failed") {
            $name = if ($Mode -eq "DEV") { "LAST-ERROR.txt" } else { "LAST-ERROR-RELEASE.txt" }
            ($report | ConvertTo-Json) | Set-Content -Encoding UTF8 -LiteralPath (Join-Path $dir $name)
        }
    } catch { Write-Warning "Nie zapisano raportu lokalnego." }
}

function Start-NikioReportWorker([string]$Root) {
    try {
        $dir = Join-Path $Root "release"
        if (-not (Test-Path -LiteralPath (Join-Path $dir "reporting.enabled"))) { return }
        $scriptPath = Join-Path $Root "packaging\builder_report.py"
        if (-not (Test-Path -LiteralPath $scriptPath)) { return }
        $python = Join-Path $Root "windows\receiver\.venv\Scripts\python.exe"
        $args = '"' + $scriptPath + '"'
        if (-not (Test-Path -LiteralPath $python)) {
            $launcher = Get-Command py.exe -ErrorAction SilentlyContinue
            if (-not $launcher) { return }
            $python = $launcher.Source
            $args = '-3 ' + $args
        }
        Start-Process -FilePath $python -ArgumentList $args -WorkingDirectory $Root -WindowStyle Hidden | Out-Null
    } catch { Write-Warning "Nie uruchomiono workera raportowania." }
}
