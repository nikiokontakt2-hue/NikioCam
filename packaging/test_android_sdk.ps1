$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "android_sdk.ps1")
. (Join-Path $PSScriptRoot "builder_report.ps1")
$Root = Join-Path ([IO.Path]::GetTempPath()) ("nikio sdk " + [Guid]::NewGuid().ToString("N"))
$Repo = Join-Path $Root "repo"
$Sdk = Join-Path $Root "custom sdk"
$OriginalHome = $env:ANDROID_HOME
$OriginalRoot = $env:ANDROID_SDK_ROOT
try {
    New-Item -ItemType Directory -Force -Path (Join-Path $Repo "app"),(Join-Path $Sdk "platforms\android-36") | Out-Null
    [IO.File]::WriteAllText((Join-Path $Repo "app\build.gradle"),"compileSdk 36")
    [IO.File]::WriteAllText((Join-Path $Sdk "platforms\android-36\android.jar"),"test only")
    $Missing = @(Get-NikioSdkMissing $Sdk "36")
    if ($Missing.Count -ne 2 -or "build-tools;36.0.0" -notin $Missing -or "platform-tools" -notin $Missing) { throw "Missing packages not detected." }
    New-Item -ItemType Directory -Force -Path (Join-Path $Sdk "build-tools\36.0.0\lib"),(Join-Path $Sdk "platform-tools") | Out-Null
    foreach ($File in @("build-tools\36.0.0\lib\apksigner.jar","build-tools\36.0.0\aapt2.exe","platform-tools\adb.exe")) { [IO.File]::WriteAllText((Join-Path $Sdk $File),"fixture") }
    if (@(Get-NikioSdkMissing $Sdk "36").Count) { throw "Complete fixture not detected." }
    if ((Find-NikioAndroidSdk @((Join-Path $Root "missing"),$Sdk)) -cne $Sdk) { throw "Custom SDK not detected." }
    if ($null -ne (Find-NikioAndroidSdk @($Repo))) { throw "Non SDK accepted." }
    $Partial = Join-Path $Root "partial sdk"
    New-Item -ItemType Directory -Force -Path (Join-Path $Partial "platform-tools") | Out-Null
    if ((Resolve-NikioAndroidSdk $Repo @($Partial,$Sdk)) -cne $Sdk) { throw "Complete automatic SDK masked by partial root." }
    if ((Resolve-NikioAndroidSdk $Repo @($Partial)) -cne $Partial) { throw "Partial root lost for setup." }
    $Evidence = Join-Path $Root "evidence"
    New-Item -ItemType Directory -Path $Evidence | Out-Null
    $Marker = Join-Path $Evidence "android-step.txt"
    $null = Resolve-NikioAndroidSdk $Repo @((Join-Path $Root "missing")) -EvidenceDir $Evidence
    if ((Get-Content -Raw -LiteralPath $Marker).Trim() -cne "sdk-auto-missing") { throw "Missing automatic SDK not classified." }
    $Explicit = Join-Path $Repo "local.properties"
    [IO.File]::WriteAllText($Explicit,("sdk.dir=" + (ConvertTo-NikioSdkProperty $Partial)))
    if ((Resolve-NikioAndroidSdk $Repo @($Sdk)) -cne $Partial) { throw "Explicit SDK silently replaced." }
    [IO.File]::WriteAllText($Explicit,("sdk.dir=" + (ConvertTo-NikioSdkProperty (Join-Path $Root "missing"))))
    $null = Resolve-NikioAndroidSdk $Repo @($Sdk) -EvidenceDir $Evidence
    if ((Get-Content -Raw -LiteralPath $Marker).Trim() -cne "sdk-configured-missing") { throw "Missing configured SDK not classified." }
    [IO.File]::WriteAllText($Explicit,"sdk.dir=relative")
    $Rejected = $false
    try { Resolve-NikioAndroidSdk $Repo @($Sdk) -EvidenceDir $Evidence | Out-Null } catch { $Rejected = $true }
    if (-not $Rejected -or (Get-Content -Raw -LiteralPath $Marker).Trim() -cne "sdk-config-invalid") { throw "Invalid configuration not classified." }
    Remove-Item -LiteralPath $Explicit
    if ((ConvertTo-NikioSdkProperty 'C:\My SDK\test') -cne 'C\:\\My\ SDK\\test') { throw "Java property escaping failed." }
    if ((ConvertTo-NikioSdkProperty ([string][char]0x0142)) -cne '\u0142') { throw "Unicode path escaping failed." }
    Initialize-NikioAndroidSdk $Repo @($Sdk)
    $Properties = Join-Path $Repo "local.properties"
    $Expected = "sdk.dir=" + (ConvertTo-NikioSdkProperty $Sdk)
    if ((Get-Content -Raw -LiteralPath $Properties).Trim() -cne $Expected) { throw "SDK properties incorrect." }
    if ((Get-NikioConfiguredSdk $Repo) -cne $Sdk) { throw "SDK properties round trip failed." }
    $Custom = "other.property=preserve" + [Environment]::NewLine + $Expected
    [IO.File]::WriteAllText($Properties,$Custom)
    Initialize-NikioAndroidSdk $Repo @((Join-Path $Root "missing"))
    if ([IO.File]::ReadAllText($Properties) -cne $Custom) { throw "Existing configuration overwritten." }
    $Invalid = "sdk.dir=" + (ConvertTo-NikioSdkProperty (Join-Path $Root "missing"))
    [IO.File]::WriteAllText($Properties,$Invalid)
    $Rejected = $false
    try { Initialize-NikioAndroidSdk $Repo @($Sdk) } catch { $Rejected = $true }
    if (-not $Rejected -or [IO.File]::ReadAllText($Properties) -cne $Invalid) { throw "Explicit invalid SDK silently replaced." }
    Remove-Item -LiteralPath $Properties
    $Rejected = $false
    try { Initialize-NikioAndroidSdk $Repo @((Join-Path $Root "missing")) } catch { $Rejected = $true }
    if (-not $Rejected -or (Test-Path -LiteralPath $Properties)) { throw "Missing SDK did not fail safely." }
    $PackageFile = New-NikioSdkPackageFile $Root "platforms;android-36" "36"
    if ([IO.File]::ReadAllText($PackageFile).Trim() -cne "platforms;android-36") { throw "Package file changed package ID." }
    $Rejected = $false
    try { New-NikioSdkPackageFile $Root "platforms;android-37" "36" | Out-Null } catch { $Rejected = $true }
    if (-not $Rejected) { throw "Unrequested platform accepted." }
    # Reproduce the actual SDK 37 packaging regression: bare 37 and 36 do
    # not satisfy explicit 37.0, even when their android.jar exists.
    $GradleFile = Join-Path $Repo "app\build.gradle"
    [IO.File]::WriteAllText($GradleFile,"compileSdk { version = release(37) { minorApiLevel = 0 } }")
    if ((Get-NikioCompileSdk $Repo) -cne "37.0") { throw "Minor SDK parser failed." }
    New-Item -ItemType Directory -Force -Path (Join-Path $Sdk "platforms\android-37"),(Join-Path $Sdk "platforms\android-37.1") | Out-Null
    foreach ($Platform in @("37","37.1")) { [IO.File]::WriteAllText((Join-Path $Sdk "platforms\android-$Platform\android.jar"),"fixture") }
    $Missing = @(Get-NikioSdkMissing $Sdk "37.0")
    if ($Missing.Count -ne 1 -or $Missing[0] -cne "platforms;android-37.0") { throw "Exact minor platform not required." }
    New-Item -ItemType Directory -Force -Path (Join-Path $Sdk "platforms\android-37.0") | Out-Null
    [IO.File]::WriteAllText((Join-Path $Sdk "platforms\android-37.0\android.jar"),"fixture")
    if (@(Get-NikioSdkMissing $Sdk "37.0").Count) { throw "Exact minor platform not detected." }
    $PackageFile = New-NikioSdkPackageFile $Root "platforms;android-37.0" "37.0"
    if ([IO.File]::ReadAllText($PackageFile).Trim() -cne "platforms;android-37.0") { throw "Minor package file changed ID." }
    foreach ($Wrong in @("platforms;android-37","platforms;android-37.1","platforms;android-36")) {
        $Rejected = $false
        try { New-NikioSdkPackageFile $Root $Wrong "37.0" | Out-Null } catch { $Rejected = $true }
        if (-not $Rejected) { throw "Wrong platform accepted." }
    }
    foreach ($Invalid in @("compileSdk 37","compileSdk 36`ncompileSdk { version = release(37) { minorApiLevel = 0 } }","compileSdk { version = release(37) }")) {
        [IO.File]::WriteAllText($GradleFile,$Invalid)
        $Rejected = $false
        try { Get-NikioCompileSdk $Repo | Out-Null } catch { $Rejected = $true }
        if (-not $Rejected) { throw "Ambiguous or incomplete SDK declaration accepted." }
    }
    $OldTool = Join-Path $Sdk "cmdline-tools\9.0\bin"
    $NewTool = Join-Path $Sdk "cmdline-tools\19.0\bin"
    $PinnedTool = Join-Path $Sdk "cmdline-tools\nikio-15859902\bin"
    New-Item -ItemType Directory -Force -Path $OldTool,$NewTool,$PinnedTool | Out-Null
    foreach ($Tool in @($OldTool,$NewTool,$PinnedTool)) { [IO.File]::WriteAllText((Join-Path $Tool "sdkmanager.bat"),"fixture only") }
    if ((Find-NikioSdkManager $Sdk) -cne (Join-Path $PinnedTool "sdkmanager.bat")) { throw "Pinned manager not preferred." }
    Remove-Item -LiteralPath (Join-Path $PinnedTool "sdkmanager.bat")
    if ((Find-NikioSdkManager $Sdk) -cne (Join-Path $NewTool "sdkmanager.bat")) { throw "Newest installed manager not preferred." }
    Write-Host "PASS: SDK detection, escaping, package file, manager selection, preservation and missing SDK."
} finally {
    $env:ANDROID_HOME = $OriginalHome
    $env:ANDROID_SDK_ROOT = $OriginalRoot
    Remove-Item -LiteralPath $Root -Recurse -Force -ErrorAction SilentlyContinue
}
