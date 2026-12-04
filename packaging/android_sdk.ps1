# Reuse Android Studio's installed SDK without silently replacing user settings.
function ConvertTo-NikioSdkProperty([string]$Path) {
    $Builder = New-Object Text.StringBuilder
    foreach ($Char in $Path.ToCharArray()) {
        $Number = [int]$Char
        if ($Char -eq '\') { [void]$Builder.Append('\\') }
        elseif ($Char -eq ':' -or $Char -eq ' ' -or $Char -eq '=' -or $Char -eq '#' -or $Char -eq '!') { [void]$Builder.Append('\').Append($Char) }
        elseif ($Number -lt 32 -or $Number -gt 126) { [void]$Builder.Append(('\u{0:x4}' -f $Number)) }
        else { [void]$Builder.Append($Char) }
    }
    return $Builder.ToString()
}
function Find-NikioAndroidSdk([string[]]$Candidates) {
    foreach ($Candidate in $Candidates) {
        if ([string]::IsNullOrWhiteSpace($Candidate)) { continue }
        try {
            if ($Candidate -notmatch '^[A-Za-z]:[\\/]') { continue }
            $Directory = Get-Item -LiteralPath $Candidate -ErrorAction Stop
            if (-not $Directory.PSIsContainer) { continue }
            foreach ($Marker in @("platforms","platform-tools","cmdline-tools","build-tools")) {
                if (Test-Path -LiteralPath (Join-Path $Directory.FullName $Marker) -PathType Container) { return $Directory.FullName }
            }
        } catch { continue }
    }
    return $null
}
function Initialize-NikioAndroidSdk([string]$Repo,[string[]]$Candidates = @($env:ANDROID_HOME,$env:ANDROID_SDK_ROOT,(Join-Path $env:LOCALAPPDATA "Android\Sdk"))) {
    $Properties = Join-Path $Repo "local.properties"
    if (Test-Path -LiteralPath $Properties) {
        if (-not (Test-Path -LiteralPath $Properties -PathType Leaf)) { throw "local.properties nie jest plikiem." }
        Write-Host "Android SDK: zachowano istniejacy local.properties."
        return
    }
    $Sdk = Find-NikioAndroidSdk $Candidates
    if (-not $Sdk) { throw "Nie znaleziono Android SDK. Ustaw ANDROID_HOME lub zainstaluj SDK w Android Studio (SDK Manager). Nie zmieniono konfiguracji." }
    $Content = "sdk.dir=" + (ConvertTo-NikioSdkProperty $Sdk) + [Environment]::NewLine
    $Temp = Join-Path $Repo (".sdk-" + [Guid]::NewGuid().ToString("N") + ".tmp")
    try {
        [IO.File]::WriteAllText($Temp,$Content,[Text.Encoding]::ASCII)
        # A concurrent user-created properties file must not be overwritten.
        [IO.File]::Move($Temp,$Properties)
    } finally { if (Test-Path -LiteralPath $Temp) { Remove-Item -LiteralPath $Temp -Force -ErrorAction SilentlyContinue } }
    $env:ANDROID_HOME = $Sdk
    $env:ANDROID_SDK_ROOT = $Sdk
    Write-Host "Android SDK: znaleziono zainstalowane narzedzia; utworzono local.properties."
    $Api = [regex]::Match((Get-Content -Raw -LiteralPath (Join-Path $Repo "app\build.gradle")),'(?m)^\s*compileSdk\s+(\d+)\b')
    if ($Api.Success -and -not (Test-Path -LiteralPath (Join-Path $Sdk ("platforms\android-" + $Api.Groups[1].Value + "\android.jar")) -PathType Leaf)) {
        Write-Warning ("Brak lokalnej platformy Android API " + $Api.Groups[1].Value + ". Gradle moze wymagac instalacji przez SDK Manager i zaakceptowanych licencji.")
    }
}
