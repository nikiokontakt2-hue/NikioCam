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
function Find-NikioAndroidSdk([string[]]$Candidates,[string]$Api = "") {
    $First = $null
    foreach ($Candidate in $Candidates) {
        if ([string]::IsNullOrWhiteSpace($Candidate)) { continue }
        try {
            if ($Candidate -notmatch '^[A-Za-z]:[\\/]') { continue }
            $Directory = Get-Item -LiteralPath $Candidate -ErrorAction Stop
            if (-not $Directory.PSIsContainer) { continue }
            foreach ($Marker in @("platforms","platform-tools","cmdline-tools","build-tools")) {
                if (Test-Path -LiteralPath (Join-Path $Directory.FullName $Marker) -PathType Container) {
                    if (-not $First) { $First = $Directory.FullName }
                    if (-not $Api -or @(Get-NikioSdkMissing $Directory.FullName $Api).Count -eq 0) { return $Directory.FullName }
                    break
                }
            }
        } catch { continue }
    }
    return $First
}
function Test-JavaHome([string]$Path) {
    if ([string]::IsNullOrWhiteSpace($Path)) { return $false }
    return ((Test-Path (Join-Path $Path "bin\java.exe")) -and (Test-Path (Join-Path $Path "bin\javac.exe")))
}

function Configure-Java {
    # Refresh the installed machine/user environment without restarting the builder.
    if (-not (Test-JavaHome $env:JAVA_HOME)) {
        foreach ($Scope in @('User','Machine')) {
            $HomePath = [Environment]::GetEnvironmentVariable('JAVA_HOME',$Scope)
            if (Test-JavaHome $HomePath) { $env:JAVA_HOME = $HomePath; break }
        }
    }
    # Use an existing valid Java installation.
    if (Test-JavaHome $env:JAVA_HOME) {
        $env:Path = (Join-Path $env:JAVA_HOME "bin") + ";" + $env:Path
        Write-Host "Java wykryta przez JAVA_HOME: $env:JAVA_HOME"
        return
    }

    # 2) Se java ja estiver no PATH, tente derivar JAVA_HOME dele.
    $JavaCmd = Get-Command java.exe -ErrorAction SilentlyContinue
    if ($JavaCmd) {
        try {
            $JavaExe = (Get-Item $JavaCmd.Source).FullName
            $Derived = Split-Path -Parent (Split-Path -Parent $JavaExe)
            if (Test-JavaHome $Derived) {
                $env:JAVA_HOME = $Derived
                $env:Path = (Join-Path $env:JAVA_HOME "bin") + ";" + $env:Path
                Write-Host "Java wykryta przez PATH: $env:JAVA_HOME"
                return
            }
        } catch {
            # Continua para a deteccao do JBR do Android Studio.
        }
    }

    # 3) Android Studio traz um JDK/JBR proprio. Esse e o caminho mais comum
    #    e evita obrigar o usuario final/dev a instalar outro Java separado.
    $Candidates = @(
        (Join-Path $env:ProgramFiles "Android\Android Studio\jbr"),
        (Join-Path $env:ProgramFiles "Android\Android Studio\jre"),
        (Join-Path $env:LOCALAPPDATA "Programs\Android Studio\jbr"),
        (Join-Path $env:LOCALAPPDATA "Programs\Android Studio\jre")
    )

    foreach ($Candidate in $Candidates) {
        if (Test-JavaHome $Candidate) {
            $env:JAVA_HOME = $Candidate
            $env:Path = (Join-Path $env:JAVA_HOME "bin") + ";" + $env:Path
            Write-Host "Java wykryta w Android Studio: $env:JAVA_HOME"
            return
        }
    }

    throw @"
Nie znaleziono Java/JDK.

O Android Studio normalmente inclui um JBR em:
  C:\Program Files\Android\Android Studio\jbr

Se seu Android Studio estiver em outro local, defina JAVA_HOME antes de executar:
  `$env:JAVA_HOME = 'CAMINHO_DO_JDK'
  `$env:Path = "`$env:JAVA_HOME\bin;`$env:Path"
"@
}


function Get-NikioSdkCandidates {
    $List = @($env:ANDROID_HOME,$env:ANDROID_SDK_ROOT)
    foreach ($Scope in @("User","Machine")) {
        foreach ($Name in @("ANDROID_HOME","ANDROID_SDK_ROOT")) {
            $List += [Environment]::GetEnvironmentVariable($Name,$Scope)
        }
    }
    $List += (Join-Path $env:LOCALAPPDATA "Android\Sdk")
    $List += (Join-Path $env:USERPROFILE "Android\Sdk")
    if ($env:ProgramFiles) { $List += Join-Path $env:ProgramFiles "Android\android-sdk" }
    $Adb = Get-Command adb.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($Adb) {
        $Parent = Split-Path -Parent $Adb.Source
        if ((Split-Path -Leaf $Parent) -ieq "platform-tools") { $List += Split-Path -Parent $Parent }
    }
    return @($List | Where-Object { $_ } | Select-Object -Unique)
}
function Get-NikioConfiguredSdk([string]$Repo) {
    $Path = Join-Path $Repo "local.properties"
    if (-not (Test-Path -LiteralPath $Path)) { return }
    $Item = Get-Item -LiteralPath $Path -ErrorAction Stop
    if ($Item.PSIsContainer -or $Item.Length -gt 65536) { throw "Nieprawidlowy local.properties." }
    $Text = [Text.Encoding]::GetEncoding(28591).GetString([IO.File]::ReadAllBytes($Item.FullName))
    $MatchesFound = [regex]::Matches($Text,'(?m)^[ \t]*sdk\.dir[ \t]*[=:][ \t]*([^\r\n]+)')
    if (-not $MatchesFound.Count) { return }
    if ($MatchesFound.Count -ne 1) { throw "Niejednoznaczny sdk.dir; zachowano ustawienia." }
    $Raw = $MatchesFound[0].Groups[1].Value
    # Java properties escaping; do not rewrite the existing file.
    $Decoded = [regex]::Replace($Raw,'\\(u[0-9a-fA-F]{4}|.)',[Text.RegularExpressions.MatchEvaluator]{
        param($Match)
        $Value = $Match.Groups[1].Value
        if ($Value -cmatch '^u[0-9a-fA-F]{4}$') { return [string][char][Convert]::ToInt32($Value.Substring(1),16) }
        switch -CaseSensitive ($Value) {
            't' { return [string][char]9 }
            'r' { return [string][char]13 }
            'n' { return [string][char]10 }
            'f' { return [string][char]12 }
            default { return $Value }
        }
    })
    if ($Decoded -notmatch '^[A-Za-z]:[\\/]' -or $Decoded -match '[\r\n\x00]') { throw "Nieprawidlowy sdk.dir; zachowano ustawienia." }
    return $Decoded
}
function Resolve-NikioAndroidSdk([string]$Repo,[string[]]$Candidates = @(Get-NikioSdkCandidates),[string]$EvidenceDir = "") {
    try { $Configured = Get-NikioConfiguredSdk $Repo }
    catch {
        if ($EvidenceDir) { Set-NikioDiagnosticStep $EvidenceDir "android" "sdk-config-invalid" }
        throw
    }
    # Explicit project configuration is authoritative, even if incomplete.
    if ($Configured) {
        $Sdk = Find-NikioAndroidSdk @($Configured)
        if (-not $Sdk -and $EvidenceDir) { Set-NikioDiagnosticStep $EvidenceDir "android" "sdk-configured-missing" }
        return $Sdk
    }
    # For automatic discovery, prefer a complete SDK over the first partial root.
    # If none is complete, preserve the first root for explicit package setup.
    $Sdk = Find-NikioAndroidSdk $Candidates (Get-NikioCompileSdk $Repo)
    if (-not $Sdk -and $EvidenceDir) { Set-NikioDiagnosticStep $EvidenceDir "android" "sdk-auto-missing" }
    return $Sdk
}
function Get-NikioCompileSdk([string]$Repo) {
    $Source = Get-Content -Raw -LiteralPath (Join-Path $Repo "app\build.gradle")
    # Match the explicit released minor-SDK DSL; use the exact same identifier for
    # Gradle, sdkmanager and the on-disk platform directory. No aliases or fallback.
    $Minor = [regex]::Matches($Source,'(?m)^[ \t]*compileSdk\s*\{\s*version\s*=\s*release\((\d{1,3})\)\s*\{\s*minorApiLevel\s*=\s*(\d{1,2})\s*\}\s*\}')
    $Legacy = [regex]::Matches($Source,'(?m)^[ \t]*compileSdk\s+(?:=\s*)?(\d{1,3})[ \t]*\r?$')
    $Declarations = [regex]::Matches($Source,'(?m)^[ \t]*compileSdk(?:\s|\{)')
    if ($Declarations.Count -ne 1 -or $Minor.Count + $Legacy.Count -ne 1) { throw "Nie odczytano jednoznacznego compileSdk." }
    if ($Minor.Count -eq 1) {
        return ($Minor[0].Groups[1].Value + "." + $Minor[0].Groups[2].Value)
    }
    $Api = $Legacy[0].Groups[1].Value
    if ([int]$Api -ge 37) { throw "API 37+ wymaga jawnego minorApiLevel (np. 37.0)." }
    return $Api
}
function Get-NikioSdkMissing([string]$Sdk,[string]$Api) {
    if ($Api -cnotmatch '^\d{1,3}(?:\.\d{1,2})?$' -or ([int]($Api.Split('.')[0]) -ge 37 -and $Api -notmatch '\.')) { throw "Nieprawidlowy identyfikator platformy SDK." }
    if (-not (Test-Path -LiteralPath (Join-Path $Sdk ("platforms\android-" + $Api + "\android.jar")) -PathType Leaf)) { "platforms;android-$Api" }
    # AGP 9.3 uses Build Tools 36.0.0 by default.
    if (-not (Test-Path -LiteralPath (Join-Path $Sdk "build-tools\36.0.0\lib\apksigner.jar") -PathType Leaf) -or
        -not (Test-Path -LiteralPath (Join-Path $Sdk "build-tools\36.0.0\aapt2.exe") -PathType Leaf)) { "build-tools;36.0.0" }
    if (-not (Test-Path -LiteralPath (Join-Path $Sdk "platform-tools\adb.exe") -PathType Leaf)) { "platform-tools" }
}
function Set-NikioSdkEnvironment([string]$Repo,[string]$Sdk) {
    $Properties = Join-Path $Repo "local.properties"
    if (-not (Test-Path -LiteralPath $Properties)) {
        $Content = "sdk.dir=" + (ConvertTo-NikioSdkProperty $Sdk) + [Environment]::NewLine
        $Temp = Join-Path $Repo (".sdk-" + [Guid]::NewGuid().ToString("N") + ".tmp")
        try {
            [IO.File]::WriteAllText($Temp,$Content,[Text.Encoding]::ASCII)
            [IO.File]::Move($Temp,$Properties)
        } finally { if (Test-Path -LiteralPath $Temp) { Remove-Item -LiteralPath $Temp -Force -ErrorAction SilentlyContinue } }
    }
    $env:ANDROID_HOME = $Sdk
    $env:ANDROID_SDK_ROOT = $Sdk
}
function Initialize-NikioAndroidSdk([string]$Repo,[string[]]$Candidates = @(Get-NikioSdkCandidates),[string]$EvidenceDir = "") {
    if ($EvidenceDir) { Set-NikioDiagnosticStep $EvidenceDir "android" "sdk-discover" }
    $Sdk = Resolve-NikioAndroidSdk $Repo $Candidates -EvidenceDir $EvidenceDir
    if (-not $Sdk) {
        throw "Nie znaleziono Android SDK. Uzyj przycisku Przygotuj Android SDK w builderze."
    }
    if ($EvidenceDir) { Set-NikioDiagnosticStep $EvidenceDir "android" "sdk-config-write" }
    Set-NikioSdkEnvironment $Repo $Sdk
    if ($EvidenceDir) { Set-NikioDiagnosticStep $EvidenceDir "android" "sdk-packages" }
    $Missing = @(Get-NikioSdkMissing $Sdk (Get-NikioCompileSdk $Repo))
    if ($Missing.Count) { throw ("Brak pakietow SDK: " + ($Missing -join ", ") + ". Uzyj Przygotuj Android SDK.") }
    Write-Host "Android SDK: gotowy."
}

# sdkmanager.bat is a CMD wrapper. Avoid passing semicolon-separated identifiers
# through Windows PowerShell native-command quoting and CMD parsing.
function New-NikioSdkPackageFile([string]$Directory,[string]$PackageId,[string]$Api) {
    if ($Api -cnotmatch '^\d{1,3}(?:\.\d{1,2})?$' -or ([int]($Api.Split('.')[0]) -ge 37 -and $Api -notmatch '\.') -or $PackageId -cnotin @("platforms;android-$Api","build-tools;36.0.0","platform-tools")) { throw "Nieprawidlowy identyfikator pakietu SDK." }
    $Path = Join-Path $Directory ("sdk-package-" + [Guid]::NewGuid().ToString("N") + ".txt")
    [IO.File]::WriteAllText($Path,$PackageId + [Environment]::NewLine,[Text.Encoding]::ASCII)
    return $Path
}
function Find-NikioSdkManager([string]$Sdk) {
    $Tools = Join-Path $Sdk "cmdline-tools"
    $Candidates = @(Get-ChildItem -LiteralPath $Tools -Directory -ErrorAction SilentlyContinue)
    $Ordered = @($Candidates | Where-Object { $_.Name -match '^nikio-\d+$' } | Sort-Object { [long]($_.Name.Substring(6)) } -Descending)
    $Ordered += @($Candidates | Where-Object { $_.Name -eq "latest" })
    $Ordered += @($Candidates | Where-Object { $_.Name -match '^\d+(\.\d+){0,3}$' } | Sort-Object { $Name = $_.Name; if ($Name -notmatch '\.') { $Name += '.0' }; [version]$Name } -Descending)
    $Ordered += @($Candidates | Where-Object { $_.Name -notmatch '^(nikio-\d+|latest|\d+(\.\d+){0,3})$' })
    foreach ($Candidate in $Ordered) {
        $Manager = Join-Path $Candidate.FullName "bin\sdkmanager.bat"
        if (Test-Path -LiteralPath $Manager -PathType Leaf) { return $Manager }
    }
    return $null
}
