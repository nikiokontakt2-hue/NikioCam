$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "android_sdk.ps1")
$Root = Join-Path ([IO.Path]::GetTempPath()) ("nikio sdk " + [Guid]::NewGuid().ToString("N"))
$Repo = Join-Path $Root "repo"
$Sdk = Join-Path $Root "custom sdk"
$OriginalHome = $env:ANDROID_HOME
$OriginalRoot = $env:ANDROID_SDK_ROOT
try {
    New-Item -ItemType Directory -Force -Path (Join-Path $Repo "app"),(Join-Path $Sdk "platforms\android-37") | Out-Null
    [IO.File]::WriteAllText((Join-Path $Repo "app\build.gradle"),"compileSdk 37")
    [IO.File]::WriteAllText((Join-Path $Sdk "platforms\android-37\android.jar"),"test only")
    $Missing = @(Get-NikioSdkMissing $Sdk "37")
    if ($Missing.Count -ne 2 -or "build-tools;36.0.0" -notin $Missing -or "platform-tools" -notin $Missing) { throw "Missing packages not detected." }
    New-Item -ItemType Directory -Force -Path (Join-Path $Sdk "build-tools\36.0.0\lib"),(Join-Path $Sdk "platform-tools") | Out-Null
    foreach ($File in @("build-tools\36.0.0\lib\apksigner.jar","build-tools\36.0.0\aapt2.exe","platform-tools\adb.exe")) { [IO.File]::WriteAllText((Join-Path $Sdk $File),"fixture") }
    if (@(Get-NikioSdkMissing $Sdk "37").Count) { throw "Complete fixture not detected." }
    if ((Find-NikioAndroidSdk @((Join-Path $Root "missing"),$Sdk)) -cne $Sdk) { throw "Custom SDK not detected." }
    if ($null -ne (Find-NikioAndroidSdk @($Repo))) { throw "Non SDK accepted." }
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
    Write-Host "PASS: SDK detection, escaping, custom path, preservation and missing SDK."
} finally {
    $env:ANDROID_HOME = $OriginalHome
    $env:ANDROID_SDK_ROOT = $OriginalRoot
    Remove-Item -LiteralPath $Root -Recurse -Force -ErrorAction SilentlyContinue
}
