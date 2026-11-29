# Bounded read-only GitHub lookup. Never use this for builds or mutating git commands.
function ConvertFrom-NikioRemoteHead([string]$Output) {
    $line = $Output.Trim()
    if ($line -cnotmatch '^([0-9a-f]{40})[ \t]+refs/heads/main$') {
        throw "Invalid remote SHA."
    }
    return $Matches[1]
}

function Get-NikioRemoteHead([string]$Repo, [int]$TimeoutMs = 40000) {
    if ($TimeoutMs -lt 1000 -or $TimeoutMs -gt 120000) { throw "Invalid remote timeout." }
    $git = Get-Command git -CommandType Application -ErrorAction Stop | Select-Object -First 1
    $info = New-Object System.Diagnostics.ProcessStartInfo
    $info.FileName = $git.Source
    $info.Arguments = "-c http.lowSpeedLimit=1000 -c http.lowSpeedTime=30 ls-remote --exit-code origin refs/heads/main"
    $info.WorkingDirectory = $Repo
    $info.UseShellExecute = $false
    $info.CreateNoWindow = $true
    $info.RedirectStandardOutput = $true
    $info.RedirectStandardError = $true
    $info.EnvironmentVariables["GIT_TERMINAL_PROMPT"] = "0"
    $info.EnvironmentVariables["GCM_INTERACTIVE"] = "Never"
    $proc = New-Object System.Diagnostics.Process
    $proc.StartInfo = $info
    $clock = [Diagnostics.Stopwatch]::StartNew()
    try {
        [void]$proc.Start()
        $out = $proc.StandardOutput.ReadToEndAsync()
        $err = $proc.StandardError.ReadToEndAsync()
        if (-not $proc.WaitForExit($TimeoutMs)) {
            try { $proc.Kill() } catch {}
            throw "GitHub check timed out. Will retry next cycle."
        }
        # A descendant might still own a redirected pipe. Never wait indefinitely.
        $remaining = [int][Math]::Max(0, $TimeoutMs - $clock.ElapsedMilliseconds)
        if (-not $out.Wait($remaining)) { throw "GitHub output timed out." }
        $remaining = [int][Math]::Max(0, $TimeoutMs - $clock.ElapsedMilliseconds)
        if (-not $err.Wait($remaining)) { throw "GitHub error output timed out." }
        if ($proc.ExitCode -ne 0) { throw "Cannot check origin/main. Git exit: $($proc.ExitCode)." }
        return ConvertFrom-NikioRemoteHead $out.Result
    } finally {
        $proc.Dispose()
    }
}
