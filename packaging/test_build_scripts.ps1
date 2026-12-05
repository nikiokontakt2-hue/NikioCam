# Syntax and lock preflight: no dependency installation, build or network.
$ErrorActionPreference = "Stop"
$Repo = Split-Path -Parent $PSScriptRoot
$Scripts = @(
    Get-ChildItem -LiteralPath $PSScriptRoot -Filter "*.ps1" -File
    Get-ChildItem -LiteralPath (Join-Path $Repo "windows\receiver") -Filter "*.ps1" -File
    Get-ChildItem -LiteralPath (Join-Path $Repo "obs-plugin") -Filter "*.ps1" -File
)
$Failed = @()
foreach ($Script in $Scripts) {
    $Tokens = $null
    $Errors = $null
    $Ast = [System.Management.Automation.Language.Parser]::ParseFile(
        $Script.FullName, [ref]$Tokens, [ref]$Errors)
    if ($Script.Name -eq "builder_gui.ps1" -and -not $Errors) {
        $functions = $Ast.FindAll({param($Node) $Node -is [System.Management.Automation.Language.FunctionDefinitionAst]}, $true)
        $duplicates = @($functions | Group-Object Name | Where-Object Count -gt 1)
        foreach ($duplicate in $duplicates) { $Failed += "builder_gui.ps1: duplicate function $($duplicate.Name)" }
        $entryPoints = $Ast.FindAll({param($Node)
            $Node -is [System.Management.Automation.Language.InvokeMemberExpressionAst] -and
            -not $Node.Static -and $Node.Expression.Extent.Text -eq '$Form' -and
            $Node.Member.Extent.Text -eq 'ShowDialog'
        }, $true)
        if (@($entryPoints).Count -ne 1) { $Failed += "builder_gui.ps1: expected one GUI entry point" }
    }
    foreach ($Problem in $Errors) {
        $Failed += "$($Script.Name):$($Problem.Extent.StartLineNumber): $($Problem.Message)"
    }
}
if ($Failed.Count) {
    $Failed | ForEach-Object { Write-Host $_ -ForegroundColor Red }
    throw "PowerShell syntax preflight failed."
}
Write-Host "PASS: parsed $($Scripts.Count) PowerShell scripts."
# All explicit ReportStage assignments must be accepted by both reporters.
$PsReport = Get-Content -Raw -LiteralPath (Join-Path $PSScriptRoot "builder_report.ps1")
$PyReport = Get-Content -Raw -LiteralPath (Join-Path $PSScriptRoot "builder_report.py")
$PsAllowed = [regex]::Match($PsReport, '\$Stage -notin @\(([^)]*)\)')
$PyAllowed = [regex]::Match($PyReport, '(?m)^STAGES = \(([^)]*)\)')
if (-not $PsAllowed.Success -or -not $PyAllowed.Success) { throw "Report stage allowlist missing." }
$PsStages = @([regex]::Matches($PsAllowed.Groups[1].Value, '"([^"]+)"') | ForEach-Object { $_.Groups[1].Value })
$PyStages = @([regex]::Matches($PyAllowed.Groups[1].Value, "'([^']+)'") | ForEach-Object { $_.Groups[1].Value })
if (Compare-Object $PsStages $PyStages) { throw "Report stage allowlists differ." }
foreach ($Name in @("build_all.ps1","build_release_candidate.ps1","build_production_release.ps1")) {
    $Source = Get-Content -Raw -LiteralPath (Join-Path $PSScriptRoot $Name)
    foreach ($Match in [regex]::Matches($Source, '\$ReportStage\s*=\s*"([^"]+)"')) {
        if ($Match.Groups[1].Value -notin $PsStages) { throw "Unreportable stage in $Name." }
    }
}
& (Join-Path $PSScriptRoot "test_build_lock.ps1")

& (Join-Path $PSScriptRoot "test_builder_ui_policy.ps1")

& (Join-Path $PSScriptRoot "test_builder_remote.ps1")

& (Join-Path $PSScriptRoot "test_atomic_file.ps1")

& (Join-Path $PSScriptRoot "test_release_profile.ps1")

& (Join-Path $PSScriptRoot "test_builder_layout.ps1")

& (Join-Path $PSScriptRoot "test_android_sdk.ps1")

& (Join-Path $PSScriptRoot "test_gradle_capture.ps1")

# DEV cannot report success or publish its manifest before its required integrity receipt.
# This source-policy test complements parser checks; it is not a Windows build.
$DevSource = Get-Content -Raw -LiteralPath (Join-Path $PSScriptRoot "build_all.ps1")
$GatePattern = '(?m)^        & [^\r\n]*"release_integrity\.py"\) record \$Repo \$ReportSha \$ReportVersion\r?\n        if \(\$LASTEXITCODE -ne 0\) \{ \$ReportCode = \$LASTEXITCODE; throw "[^"\r\n]+" \}'
$Gate = [regex]::Match($DevSource,$GatePattern)
$Publish = $DevSource.IndexOf('[IO.File]::Move($TempManifest, $Manifest)')
$Success = $DevSource.IndexOf('Save-NikioReport $Repo "DEV" $ReportSha $ReportVersion $ReportStage "success"')
if (-not $Gate.Success -or $Publish -le $Gate.Index -or $Success -le $Publish -or
    $DevSource.Contains('catch { Write-Warning "Brak potwierdzenia integralnosci DEV')) {
    throw "DEV integrity receipt gate missing or bypassed."
}
Write-Host "PASS: DEV receipt gate source policy."

# Signed RELEASE route, stage ordering and inherited lock.
$GuiSource = Get-Content -Raw -LiteralPath (Join-Path $PSScriptRoot "builder_gui.ps1")
$ReleaseSource = Get-Content -Raw -LiteralPath (Join-Path $PSScriptRoot "build_signed_release.ps1")
$ApkSource = Get-Content -Raw -LiteralPath (Join-Path $PSScriptRoot "build_signed_apk.ps1")
$ProductionSource = Get-Content -Raw -LiteralPath (Join-Path $PSScriptRoot "build_production_release.ps1")
if (-not $GuiSource.Contains('Join-Path $PSScriptRoot "build_signed_release.ps1"') -or
    $GuiSource.Contains('Join-Path $PSScriptRoot "build_release_candidate.ps1"')) { throw "GUI does not use signed release." }
$Gate = $ReleaseSource.IndexOf('verify $Repo $Sha $Version')
$Apk = $ReleaseSource.IndexOf('Join-Path $PSScriptRoot "build_signed_apk.ps1"')
$Package = $ReleaseSource.IndexOf('Join-Path $PSScriptRoot "build_production_release.ps1"')
if ($Gate -lt 0 -or $Apk -le $Gate -or $Package -le $Apk -or
    -not $ReleaseSource.Contains('-BuildLease $Lease.Stream -RequestId $RequestId') -or
    -not $ReleaseSource.Contains('-TimestampUrl $Timestamp -BuildLease $Lease.Stream') -or
    -not $ApkSource.Contains('Enter-NikioBuildLock $Repo $BuildLease') -or
    -not $ProductionSource.Contains('Enter-NikioBuildLock $Repo $BuildLease')) { throw "Production sequence or lock broken." }
if ($ReleaseSource -match 'Save-NikioReport[^\r\n]+"success"') { throw "Production wrapper must not claim device acceptance." }
Write-Host "PASS: signed RELEASE entry, order, inherited lock and acceptance policy."

# Completion is required separately from best-effort report delivery.
$Completion = $DevSource.IndexOf('dev_completion.py") publish')
if ($Completion -le $Publish -or $Success -le $Completion -or
    -not $DevSource.Contains('Mandatory DEV completion failed; deployment and RELEASE blocked.')) {
    throw "Mandatory DEV completion order broken."
}
if ($PsReport.Contains('Write-NikioReportFile $lastDev $json')) { throw "Optional reporter overwrites mandatory DEV completion." }
Write-Host "PASS: mandatory DEV completion gate."

# Signed OBS installs from the exact distribution, never from a fresh DEV build.
$ComponentSource = Get-Content -Raw -LiteralPath (Join-Path $PSScriptRoot "deploy_component.ps1")
$SignedObsSource = Get-Content -Raw -LiteralPath (Join-Path $PSScriptRoot "deploy_signed_obs.ps1")
$InstallerSource = Get-Content -Raw -LiteralPath (Join-Path $PSScriptRoot "build_installer.ps1")
if ($GuiSource.Contains('Start-InstalledReleaseAudit -DeployObs') -or
    -not $ComponentSource.Contains('if ($Recover -or $SignedArchive)') -or
    -not $ComponentSource.Contains('deploy_signed_obs.ps1') -or
    -not $SignedObsSource.Contains('--install-root $Target --archive-sha256 $Hash --migrate-legacy') -or
    $SignedObsSource.Contains('build_windows.ps1') -or
    -not $InstallerSource.Contains('/DMyPluginLocale=$PluginLocale') -or
    -not $ProductionSource.Contains('Join-Path $Stage "en-US.ini"')) {
    throw "Retired GUI / explicit legacy signed OBS distribution contract broken."
}
Write-Host "PASS: retired GUI / explicit legacy signed OBS distribution source policy."

# All production entry points consume the same local profile and protect passwords.
$ProfileSource = Get-Content -Raw -LiteralPath (Join-Path $PSScriptRoot "release_profile.ps1")
$AuditSource = Get-Content -Raw -LiteralPath (Join-Path $PSScriptRoot "audit_installed_release.ps1")
if (-not $ReleaseSource.Contains('Import-NikioReleaseProfile $Repo "Build"') -or
    -not $AuditSource.Contains('Import-NikioReleaseProfile $Repo "Verify"') -or
    -not $SignedObsSource.Contains('Import-NikioReleaseProfile $Repo "Obs"') -or
    -not $GuiSource.Contains('configure_release.ps1') -or
    -not $ProfileSource.Contains('[Security.Cryptography.DataProtectionScope]::CurrentUser') -or
    -not $PsReport.Contains('$Start.EnvironmentVariables.Remove($Name)') -or
    -not $ApkSource.Contains('finally { Pop-Location; Clear-NikioSigningSecrets }')) {
    throw "Local signed release profile contract broken."
}
Write-Host "PASS: local signed RELEASE profile source policy."

# Prevent the reported PS5.1 null backup binding regression in all scripts.
foreach ($Script in $Scripts) {
    $Source = Get-Content -Raw -LiteralPath $Script.FullName
    if ($Source -match '\[IO\.File\]::Replace\([^\r\n]*,\s*\$null\s*\)') { throw "Unsafe null File.Replace backup in $($Script.Name)." }
}
$AutoSource = Get-Content -Raw -LiteralPath (Join-Path $PSScriptRoot "build_release_auto.ps1")
if (-not $GuiSource.Contains('if ($Mode -eq "DEV" -and $Code -eq 0 -and (Start-AutoRelease))') -or
    -not $AutoSource.Contains('release-auto.enabled') -or
    -not $AutoSource.Contains('build_signed_release.ps1") -ExpectedHead $ExpectedHead') -or
    -not $AutoSource.Contains('Save-AutoState "candidate" 0') -or
    -not $ReleaseSource.Contains('if ($ExpectedHead -and $Head -cne $ExpectedHead) { exit 75 }')) {
    throw "RELEASE AUTO safety contract broken."
}
Write-Host "PASS: atomic persistence and opt-in same-SHA RELEASE AUTO source policy."

$AndroidSource = Get-Content -Raw -LiteralPath (Join-Path $PSScriptRoot "build_android_package.ps1")
if (-not $AndroidSource.Contains('Initialize-NikioAndroidSdk $Repo') -or -not $ApkSource.Contains('Initialize-NikioAndroidSdk $Repo') -or -not $GuiSource.Contains('Get-NikioDevFailure $DevReport $script:TargetSha') -or -not $GuiSource.Contains('Get-NikioCompletedDev $Receipt $Manifest')) {
    throw "Android SDK and local diagnostic display contract broken."
}
Write-Host "PASS: Android SDK and local DEV diagnostic source policy."

$AuthSource = Get-Content -Raw -LiteralPath (Join-Path $PSScriptRoot "reporter_auth.py")
if (-not $GuiSource.Contains('reports-disabled') -or $GuiSource.Contains('"auth","login"') -or
    -not $PsReport.Contains('reports-disabled') -or -not $PyReport.Contains('reporting_enabled(directory)') -or
    -not $AuthSource.Contains('credential.interactive=never') -or -not $AuthSource.Contains('reports-disabled')) {
    throw "Automatic reporting/opt-out contract broken."
}
Write-Host "PASS: automatic credential reuse and persistent opt-out source policy."

$SdkSource = Get-Content -Raw -LiteralPath (Join-Path $PSScriptRoot "setup_android_sdk.ps1")
if (-not $GuiSource.Contains('Start-SdkSetup') -or
    -not $GuiSource.Contains('if ($Mode -eq "SDK" -and $Code -eq 0) { $script:RetryNext=$true;') -or
    -not $SdkSource.Contains('Enter-NikioBuildLock $Repo') -or
    -not $SdkSource.Contains('https://dl.google.com/android/repository/') -or
    -not $SdkSource.Contains('Get-FileHash -LiteralPath $Zip -Algorithm SHA256') -or
    -not $SdkSource.Contains('& $Manager "--sdk_root=$Sdk" "--channel=0" "--package_file=$PackageFile"') -or
    -not $SdkSource.Contains('Save-SdkSetupState')) { throw "SDK setup contract broken." }
Write-Host "PASS: explicit SDK setup, checksum and DEV retry source policy."

# System camera and receiver never wait for an unrelated consumer process.
foreach ($Name in @("build_lock.ps1","build_virtual_camera.ps1","install_virtual_camera_admin.ps1","recover_host.ps1")) {
    $Source = Get-Content -Raw -LiteralPath (Join-Path $PSScriptRoot $Name)
    if ($Source -match '(?im)Get-Process[^\r\n]*\bobs(?:32|64)?\b') { throw "Legacy OBS process gate in system camera path: $Name" }
}
$WatcherSource=Get-Content -Raw -LiteralPath (Join-Path $PSScriptRoot "watch_builder.ps1")
if ($WatcherSource.Contains('@("android","obs")') -or -not $ComponentSource.Contains('if ($Component -eq "obs" -and $Automatic)')) {
    throw "Legacy OBS auto deployment not retired."
}
Write-Host "PASS: standalone camera source policy."

# A successfully built receiver is insufficient evidence of system camera setup.
if (-not $WatcherSource.Contains('NIKIO_CAMERA_AUTO') -or
    -not $WatcherSource.Contains('Get-NikioCameraEligibility $Receipt $Manifest $Camera $Sha') -or
    -not $WatcherSource.Contains('build_virtual_camera.ps1") -ExpectedHead $Sha -Install') -or
    $GuiSource.Contains('Start-CameraAuto')) { throw "System camera must be prepared in the verified watcher cycle, independent of GUI reload." }
Write-Host "PASS: standalone camera automatic preparation route."

$CameraBuildSource=Get-Content -Raw -LiteralPath (Join-Path $PSScriptRoot "build_virtual_camera.ps1")
$CameraToolSource=Get-Content -Raw -LiteralPath (Join-Path $PSScriptRoot "camera_toolchain.ps1")
if (-not $CameraBuildSource.Contains('if ((-not $MSBuild -or -not $SdkVersion) -and $ProvisionToolchain)') -or
    -not $CameraToolSource.Contains('Get-AuthenticodeSignature') -or
    -not $CameraToolSource.Contains('Microsoft Corporation') -or
    -not $CameraToolSource.Contains('--norestart') -or
    $WatcherSource.Contains('-ProvisionToolchain')) { throw "Camera developer provisioning consent/signature contract broken." }
Write-Host "PASS: explicit Microsoft prerequisite provisioning route."

if (-not $CameraBuildSource.Contains('/p:PlatformToolset=v143') -or
    -not $CameraBuildSource.Contains('/p:WindowsTargetPlatformVersion=') -or
    -not $CameraBuildSource.Contains('errorsonly;encoding=UTF-8') -or
    -not $CameraToolSource.Contains('Microsoft.VCToolsVersion.default.txt') -or
    -not $CameraToolSource.Contains('Microsoft.VisualStudio.Component.Windows11SDK.26100')) { throw "Native camera explicit toolset/SDK/error evidence contract broken." }
Write-Host "PASS: explicit native camera toolset and SDK."

& (Join-Path $PSScriptRoot "test_camera_toolchain.ps1")

if (-not $CameraBuildSource.Contains('camera_probe_runner.py') -or
    -not $CameraBuildSource.Contains('$script:ProbeExit -cne "00000000"') -or
    -not $CameraBuildSource.Contains('Invoke-CameraProbe $Probe "registered"') -or
    $CameraBuildSource.Contains('if ($Process.ExitCode -ne 0) { throw "Native COM probe failed." }')) { throw "COM probe must require a verified child exit and positive result." }
Write-Host "PASS: native camera probe execution contract."
