. (Join-Path $PSScriptRoot "atomic_file.ps1")
# Local fixed-field reports. Reporting failures must never change a build result.
# Callers hold the common build lease while writing reports.
function Write-NikioReportFile([string]$Path, [string]$Json) {
    $temp = "$Path.tmp"
    $Json | Set-Content -Encoding UTF8 -LiteralPath $temp
    Publish-NikioAtomicFile $temp $Path
}
function Save-NikioReport([string]$Root, [ValidateSet("DEV","RELEASE")][string]$Mode,
    [string]$Sha, [string]$Version, [string]$Stage, [string]$Result, [int]$Code, [string]$EvidenceDir = "", [string]$Step = "", [long]$ElapsedMs = -1, [string]$TargetSha = "") {
    try {
        if ($Sha -cnotmatch '^[0-9a-f]{40}$' -or $Version -notmatch '^\d{1,3}\.\d{1,3}\.\d{1,3}(-nikio)?$') { return }
        if ($Stage -notin @("preflight","android","setup","deployment-tests","windows","manifest","installer","distribution","deployment") -or
            $Result -notin @("success","failed","incomplete")) { return }
        $current = & git -C $Root rev-parse HEAD
        if ($LASTEXITCODE -ne 0 -or $current -cne $Sha) { Write-Warning "SHA zmienil sie; raport pominiety."; return }
        $dirty = & git -C $Root status --porcelain --untracked-files=no
        if ($LASTEXITCODE -ne 0 -or $dirty) { Write-Warning "Zmienione zrodla; raport pominiety."; return }
        $dir = Join-Path $Root "release"
        New-Item -ItemType Directory -Force -Path $dir | Out-Null
        $target = Join-Path $dir ("report-" + $Mode + ".json")
        $report = [ordered]@{mode=$Mode; sha=$Sha; version=$Version; stage=$Stage; result=$Result;
            code=$Code; utc=[DateTime]::UtcNow.ToString("yyyy-MM-ddTHH:mm:ssZ")}
        # Nested build helpers leave only a constant step identifier, not log text.
        if ($EvidenceDir -and $Stage -in @("android","windows")) {
            try {
                $StepFile = Join-Path $EvidenceDir ($Stage + "-step.txt")
                if ((Get-Item -LiteralPath $StepFile -ErrorAction Stop).Length -le 128) {
                    $Step = (Get-Content -Raw -LiteralPath $StepFile).Trim()
                }
            } catch {}
        }
         $report["diagnostic"] = @{step=$Step; elapsed_ms=$ElapsedMs}
        if ($Mode -eq "DEV" -and $Stage -eq "android" -and $Step -in @("gradle-clean","gradle-debug") -and $EvidenceDir) {
            try {
                $File = Join-Path $EvidenceDir "gradle.json"
                if ((Get-Item -LiteralPath $File -ErrorAction Stop).Length -le 1024) {
                    $Native = Get-Content -Raw -LiteralPath $File | ConvertFrom-Json
                    $report["diagnostic"]["gradle_reason"] = $Native.gradle_reason
                    $report["diagnostic"]["gradle_exit"] = $Native.gradle_exit
                }
            } catch {}
        }
        if ($Stage -eq "preflight" -and $TargetSha -cmatch '^[0-9a-f]{40}$') { $report["diagnostic"]["target_sha"] = $TargetSha }
        if ($Mode -eq "RELEASE") {
            $report["diagnostic"]["release_origin"] = if ($env:NIKIO_RELEASE_ORIGIN -eq "AUTO") { "auto" } elseif ($Step -eq "installed-audit") { "audit" } else { "manual" }
        }
        $lastDev = Join-Path $dir "last-success-DEV.json"
        if ($Mode -eq "RELEASE") {
            try {
                if (Test-Path -LiteralPath $lastDev) {
                    $dev = Get-Content -Raw -LiteralPath $lastDev | ConvertFrom-Json
                    if ($dev.mode -eq "DEV" -and $dev.stage -eq "manifest" -and $dev.result -eq "success" -and $dev.code -eq 0 -and $dev.sha -cmatch '^[0-9a-f]{40}$') { $report["last_dev_sha"] = $dev.sha }
                }
            } catch {}
        }
        if ($EvidenceDir) {
            $evidence = [ordered]@{}
            foreach ($suite in @("reporter","receiver","android","deployment")) {
                try {
                    $file = Join-Path $EvidenceDir ($suite + ".json")
                    $item = Get-Item -LiteralPath $file -ErrorAction Stop
                    if ($item.Length -le 8192) {
                        $evidence[$suite] = Get-Content -Raw -LiteralPath $file | ConvertFrom-Json
                    }
                } catch {}
            }
            if ($evidence.Count) { $report["tests"] = $evidence }
        }
        $json = $report | ConvertTo-Json -Compress -Depth 6
        # Publish latest first, then immutable FIFO entry. If full, latest is fallback.
        Write-NikioReportFile $target $json
        # last-success-DEV.json is a mandatory artifact receipt; only dev_completion.py publishes it.
        $spool = Join-Path $dir ("report-queue-" + $Mode)
        New-Item -ItemType Directory -Force -Path $spool | Out-Null
        $entries = @(Get-ChildItem -LiteralPath $spool -Filter "*.json" -File | Select-Object -First 128)
        if ($entries.Count -ge 128) {
            Write-Warning "Kolejka raportow $Mode pelna; zachowano najnowszy stan."
        } else {
            [long]$next = [DateTime]::UtcNow.Ticks
            foreach ($entry in $entries) {
                [long]$number = 0
                if ([long]::TryParse($entry.BaseName,[ref]$number) -and $number -ge $next) { $next = $number + 1 }
            }
            Write-NikioReportFile (Join-Path $spool ($next.ToString("D20") + ".json")) $json
        }
        if ($Result -eq "failed") {
            $name = if ($Mode -eq "DEV") { "LAST-ERROR.txt" } else { "LAST-ERROR-RELEASE.txt" }
            ($report | ConvertTo-Json -Depth 6) | Set-Content -Encoding UTF8 -LiteralPath (Join-Path $dir $name)
        }
    } catch { Write-Warning "Nie zapisano raportu lokalnego." }
}

function Start-NikioReportWorker([string]$Root) {
    try {
        $dir = Join-Path $Root "release"
        if (Test-Path -LiteralPath (Join-Path $dir "reports-disabled")) { return }
        $scriptPath = Join-Path $Root "packaging\builder_report.py"
        if (-not (Test-Path -LiteralPath $scriptPath)) { return }
        $python = Join-Path $Root "windows\receiver\.venv\Scripts\python.exe"
        $args = '"' + $scriptPath + '"'
        if (-not (Test-Path -LiteralPath $python)) {
            $launcher = Get-Command py.exe -ErrorAction SilentlyContinue
            if (-not $launcher) {
                $launcher = Get-Command python.exe -ErrorAction SilentlyContinue
                if (-not $launcher) { "python_missing" | Set-Content -Encoding ASCII -LiteralPath (Join-Path $dir "report-status.txt"); return }
                $python = $launcher.Source
            } else {
                $python = $launcher.Source
                $args = '-3 ' + $args
            }
        } else {
            # Existing virtual environment needs no launcher arguments.
        }
        # Worker launch is independent of the build result.
        
        $Start = New-Object Diagnostics.ProcessStartInfo
        $Start.FileName = $python
        $Start.Arguments = $args
        $Start.WorkingDirectory = $Root
        $Start.UseShellExecute = $false
        $Start.CreateNoWindow = $true
        # Same account and tools as other NIKIO builders, including PATH changes after startup.
        $Start.EnvironmentVariables["Path"] = [Environment]::GetEnvironmentVariable("Path","Machine") + ";" + [Environment]::GetEnvironmentVariable("Path","User") + ";" + $env:Path
        # The diagnostic process never needs production signing material.
        foreach ($Name in @("NIKIO_RELEASE_SIGNING","NIKIO_RELEASE_STORE_PASSWORD","NIKIO_RELEASE_KEY_PASSWORD","NIKIO_RELEASE_KEYSTORE","NIKIO_RELEASE_KEY_ALIAS")) {
            $Start.EnvironmentVariables.Remove($Name)
        }
        $Process = [Diagnostics.Process]::Start($Start)
        if ($Process) { $Process.Dispose() }
    } catch {
        try { "reporter_launch_failed" | Set-Content -Encoding ASCII -LiteralPath (Join-Path $dir "report-status.txt") } catch {}
        Write-Warning "Nie uruchomiono workera raportowania."
    }
}

# Local-only marker. Diagnostic I/O never changes a build result.
function Set-NikioDiagnosticStep([string]$EvidenceDir,[ValidateSet("android","windows")][string]$Stage,[string]$Step) {
    if (-not $EvidenceDir) { return }
    try {
        $path = Join-Path $EvidenceDir ($Stage + "-step.txt")
        $Step | Set-Content -Encoding ASCII -LiteralPath $path
    } catch {}
}

# Early failures before a build identity was established. Attribute to the
# actual clean checkout, not to an expected commit which may never be fetched.
function Save-NikioPreflightFailure([string]$Root,[string]$Step,[long]$ElapsedMs,[string]$TargetSha) {
    try {
        $Actual = & git -C $Root rev-parse HEAD
        if ($LASTEXITCODE -ne 0 -or $Actual -cnotmatch '^[0-9a-f]{40}$') { return }
        $match = [regex]::Match((Get-Content -Raw -LiteralPath (Join-Path $Root "app\build.gradle")), "versionName\s+\x27([^\x27]+)\x27")
        if (-not $match.Success) { return }
        Save-NikioReport $Root "DEV" $Actual $match.Groups[1].Value "preflight" "failed" 1 "" $Step $ElapsedMs $TargetSha
    } catch { Write-Warning "Nie zapisano raportu preflight." }
}
