$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "builder_report.ps1")
. (Join-Path $PSScriptRoot "gradle_capture.ps1")
if ((Get-NikioGradleReason "Could not resolve all files") -cne "dependency") { throw "Dependency classification." }
if ((Get-NikioGradleReason "SSLHandshakeException Could not GET") -cne "tls") { throw "TLS classification." }
if ((Get-NikioGradleReason "") -cne "no-output") { throw "Empty log classification." }
if ((Get-NikioGradleExcerpt ("* What went wrong:"+[Environment]::NewLine+"test failure"+[Environment]::NewLine+"* Try:")) -notmatch 'test failure$') { throw "Failure excerpt." }
$Root = Join-Path ([IO.Path]::GetTempPath()) ("nikio gradle " + [Guid]::NewGuid().ToString("N"))
try {
    New-Item -ItemType Directory -Force -Path $Root,(Join-Path $Root "evidence") | Out-Null
    & git -C $Root init -q
    if ($LASTEXITCODE -ne 0) { throw "Fixture git init." }
    & git -C $Root -c user.name=Fixture -c user.email=fixture@example.invalid -c commit.gpgsign=false commit --allow-empty -qm fixture
    if ($LASTEXITCODE -ne 0) { throw "Fixture git commit." }
    [IO.File]::WriteAllText((Join-Path $Root "gradlew.bat"),("@echo off"+[Environment]::NewLine+"echo stdout-fixture"+[Environment]::NewLine+"echo Could not resolve all files 1>&2"+[Environment]::NewLine+"exit /b 17"+[Environment]::NewLine),[Text.Encoding]::ASCII)
    $Failed = $false
    try { Invoke-NikioGradleDev $Root "assembleDebug" (Join-Path $Root "evidence") } catch { $Failed = $true }
    if (-not $Failed) { throw "Native failure lost." }
    $Release = Join-Path $Root "release"
    $Result = Get-Content -Raw -LiteralPath (Join-Path $Release "gradle-debug-result.json") | ConvertFrom-Json
    if ($Result.status -cne "failed" -or $Result.native_code -ne 17 -or $Result.reason -cne "dependency") { throw "Native failure record." }
    if ((Get-Content -Raw -LiteralPath (Join-Path $Release "gradle-debug.stdout.log")) -notmatch "stdout-fixture") { throw "Missing stdout." }
    if ((Get-Content -Raw -LiteralPath (Join-Path $Release "gradle-debug.stderr.log")) -notmatch "Could not resolve all files") { throw "Missing stderr." }
    $Evidence = Get-Content -Raw -LiteralPath (Join-Path $Root "evidence\gradle.json") | ConvertFrom-Json
    if ($Evidence.gradle_exit -ne 17 -or $Evidence.gradle_reason -cne "dependency") { throw "Missing safe evidence." }
    [IO.File]::WriteAllText((Join-Path $Root "gradlew.bat"),("@echo off"+[Environment]::NewLine+"echo success-fixture"+[Environment]::NewLine+"exit /b 0"+[Environment]::NewLine),[Text.Encoding]::ASCII)
    Invoke-NikioGradleDev $Root "assembleDebug"
    $Result = Get-Content -Raw -LiteralPath (Join-Path $Release "gradle-debug-result.json") | ConvertFrom-Json
    if ($Result.status -cne "success" -or $Result.native_code -ne 0 -or $Result.reason -cne "none") { throw "Native success record." }
    if ((Get-Content -Raw -LiteralPath (Join-Path $Release "gradle-debug.stdout.log")) -notmatch "success-fixture") { throw "Stale native log." }
    Write-Host "PASS: Gradle capture, native exit, both streams, bounded diagnostic and retry."
} finally { Remove-Item -LiteralPath $Root -Recurse -Force -ErrorAction SilentlyContinue }
