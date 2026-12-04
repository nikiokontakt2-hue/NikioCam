# Windows PowerShell transcripts do not reliably contain native process output.
# Capture both streams directly, preserve the native result and keep raw output local.
function Read-NikioGradleTail([string]$Path) {
    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) { return "" }
    $Stream = $null; $Reader = $null
    try {
        $Stream = [IO.File]::Open($Path,"Open","Read",([IO.FileShare]::ReadWrite -bor [IO.FileShare]::Delete))
        [void]$Stream.Seek([Math]::Max(0,$Stream.Length-32768),[IO.SeekOrigin]::Begin)
        $Reader = [IO.StreamReader]::new($Stream,[Text.Encoding]::UTF8,$true,4096,$false)
        $Buffer = New-Object char[] 32768
        $Length = $Reader.ReadBlock($Buffer,0,$Buffer.Length)
        return [string]::new($Buffer,0,$Length)
    } catch { return "" }
    finally { if ($Reader) { $Reader.Dispose() } elseif ($Stream) { $Stream.Dispose() } }
}
function Get-NikioGradleReason([string]$Text) {
    if ($Text -match '(?i)PKIX path building failed|SSLHandshakeException|certificate verify failed') { return "tls" }
    if ($Text -match '(?i)UnknownHostException|Read timed out|Connect timed out|Connection refused|Could not GET|Could not HEAD|SocketTimeoutException') { return "network" }
    if ($Text -match '(?i)minimum supported Gradle version|requires Gradle|Unsupported class file major version|requires Java|requires JVM|Android Gradle plugin requires Java') { return "toolchain" }
    if ($Text -match '(?i)SDK location not found|Failed to find target with hash string|Failed to find Build Tools|license.*not accepted|failed to install the following Android SDK packages') { return "sdk" }
    if ($Text -match '(?i)requires.*compile against version|requires libraries and applications that depend on it to compile against|AAR metadata|checkDebugAarMetadata') { return "aar-metadata" }
    if ($Text -match '(?i)Plugin .* was not found|Could not resolve all|Could not find com\.|Could not resolve com\.|Could not resolve org\.') { return "dependency" }
    if ($Text -match '(?i)OutOfMemoryError|Java heap space|GC overhead limit exceeded') { return "memory" }
    if ($Text -match '(?i)Manifest merger failed|Android resource linking failed|AAPT: error') { return "resources" }
    if ($Text -match '(?i)Compilation failed|cannot find symbol|compileDebugJavaWithJavac') { return "java-compile" }
    if ($Text -match '(?i)Gradle build daemon disappeared|DaemonDisappearedException') { return "daemon" }
    if ([string]::IsNullOrWhiteSpace($Text)) { return "no-output" }
    return "unclassified"
}
function Get-NikioGradleExcerpt([string]$Text) {
    if (-not $Text) { return "" }
    $Match = [regex]::Match($Text,'(?is)\*\s+What went wrong:\s*(.*?)(?=\r?\n\s*\*\s+(?:Try|Exception is|Get more help)|\r?\nBUILD FAILED|\z)')
    if ($Match.Success) { $Text = $Match.Value.Trim() }
    else { $Text = $Text.Trim(); if ($Text.Length -gt 3000) { $Text = $Text.Substring($Text.Length-3000) } }
    if ($Text.Length -gt 3000) { $Text = $Text.Substring(0,3000) }
    return $Text
}
function Invoke-NikioGradleDev([string]$Repo,[ValidateSet("clean","assembleDebug")][string]$Task,[string]$EvidenceDir = "") {
    $Release = Join-Path $Repo "release"
    New-Item -ItemType Directory -Force -Path $Release | Out-Null
    $Stem = if ($Task -eq "clean") {"gradle-clean"} else {"gradle-debug"}
    $Stdout = Join-Path $Release ($Stem + ".stdout.log")
    $Stderr = Join-Path $Release ($Stem + ".stderr.log")
    $ResultPath = Join-Path $Release ($Stem + "-result.json")
    $Head = (& git -C $Repo rev-parse HEAD)
    if ($LASTEXITCODE -ne 0 -or $Head -cnotmatch '^[0-9a-f]{40}$') { throw "Cannot identify Gradle checkout." }
    $Record = @{sha=$Head; task=$Task; status="running"; native_code=$null; reason="unclassified"}
    Write-NikioReportFile $ResultPath ($Record | ConvertTo-Json -Compress)
    $Code = -1; $Reason = "launch-failed"; $Proc = $null
    try {
        # Only constant task/flags cross CMD. The repository path is passed as WorkingDirectory,
        # not interpolated into a command line (handles spaces and shell metacharacters).
        foreach ($Path in @($Stdout,$Stderr)) {
            if (Test-Path -LiteralPath $Path) { Remove-Item -LiteralPath $Path -Force }
        }
        $Proc = Start-Process -FilePath (Join-Path $env:SystemRoot "System32\cmd.exe") -ArgumentList @("/d","/c",".\gradlew.bat",$Task,"--console=plain") -WorkingDirectory $Repo -WindowStyle Hidden -RedirectStandardOutput $Stdout -RedirectStandardError $Stderr -PassThru
        $null = $Proc.Handle
        $Proc.WaitForExit()
        if ($null -eq $Proc.ExitCode) { throw "Native Gradle exit code unavailable." }
        $Code = [int]$Proc.ExitCode
        $Output = (Read-NikioGradleTail $Stdout) + [Environment]::NewLine + (Read-NikioGradleTail $Stderr)
        $Reason = if ($Code -eq 0) {"none"} else {Get-NikioGradleReason $Output}
        # Explicit Write-Host ensures native output is present in the PowerShell transcript.
        # Full native streams are kept separately in release; never sent to GitHub.
        Write-Host "--- Gradle stdout/stderr (local tail) ---"
        Write-Host $Output
    } finally {
        if ($Proc) { $Proc.Dispose() }
        $Record.status = if ($Code -eq 0) {"success"} else {"failed"}
        $Record.native_code = $Code; $Record.reason = $Reason
        Write-NikioReportFile $ResultPath ($Record | ConvertTo-Json -Compress)
        if ($EvidenceDir -and $Code -ne 0) {
            try { Write-NikioReportFile (Join-Path $EvidenceDir "gradle.json") (@{gradle_reason=$Reason;gradle_exit=$Code} | ConvertTo-Json -Compress) } catch {}
        }
    }
    if ($Code -ne 0) { throw "Gradle $Task failed ($Reason, native exit $Code). See $Stem.stdout.log and $Stem.stderr.log." }
}
