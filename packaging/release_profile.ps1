. (Join-Path $PSScriptRoot "atomic_file.ps1")
. (Join-Path $PSScriptRoot "android_sdk.ps1")
# Production profile: encrypted at rest, tied to the current Windows user.
function Get-NikioReleaseNames {
    @("NIKIO_RELEASE_JAVA","NIKIO_RELEASE_APKSIGNER_JAR","NIKIO_RELEASE_SIGNTOOL",
      "NIKIO_WINDOWS_CERT_THUMBPRINT","NIKIO_RELEASE_TIMESTAMP_URL","NIKIO_RELEASE_KEYSTORE",
      "NIKIO_RELEASE_STORE_PASSWORD","NIKIO_RELEASE_KEY_ALIAS","NIKIO_RELEASE_KEY_PASSWORD",
      "NIKIO_RELEASE_CERT_SHA256","NIKIO_WINDOWS_CERT_SHA256")
}
function Get-NikioReleaseProfilePath {
    $Local = [Environment]::GetFolderPath([Environment+SpecialFolder]::LocalApplicationData)
    if (-not $Local) { throw "Local application data unavailable." }
    Join-Path (Join-Path $Local "NikioCam") "release-signing.dpapi"
}
function Get-NikioReleasePurposeNames([ValidateSet("Build","Verify","Obs")][string]$Purpose) {
    switch ($Purpose) {
        "Build" { Get-NikioReleaseNames }
        "Verify" { @("NIKIO_RELEASE_JAVA","NIKIO_RELEASE_APKSIGNER_JAR","NIKIO_RELEASE_CERT_SHA256","NIKIO_WINDOWS_CERT_SHA256") }
        "Obs" { "NIKIO_WINDOWS_CERT_SHA256" }
    }
}
function Get-NikioPlainFile([string]$Path) {
    $Item = Get-Item -LiteralPath $Path -Force -ErrorAction Stop
    if ($Item.PSIsContainer -or ($Item.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
        throw "Unexpected local signing profile or input."
    }
    return $Item
}
function Test-NikioProfileValues([hashtable]$Values,[string]$Repo,[ValidateSet("Build","Verify","Obs")][string]$Purpose) {
    $Names = @(Get-NikioReleasePurposeNames $Purpose)
    foreach ($Name in $Names) {
        $Value = $Values[$Name]
        if ($Value -isnot [string] -or -not $Value -or $Value.Length -gt 4096 -or $Value -match '[\r\n\x00]') { throw "Invalid or missing local signing setting: $Name" }
    }
    foreach ($Name in @("NIKIO_RELEASE_CERT_SHA256","NIKIO_WINDOWS_CERT_SHA256")) {
        if ($Name -in $Names -and $Values[$Name] -notmatch '^[0-9a-fA-F]{64}$') { throw "Independent certificate SHA256 pin required: $Name" }
    }
    foreach ($Name in @("NIKIO_RELEASE_JAVA","NIKIO_RELEASE_APKSIGNER_JAR","NIKIO_RELEASE_SIGNTOOL","NIKIO_RELEASE_KEYSTORE")) {
        if ($Name -in $Names) {
            if ($Values[$Name] -notmatch '^[a-zA-Z]:[\\/]') { throw "Absolute local path required: $Name" }
            $Item = Get-NikioPlainFile $Values[$Name]
            $Values[$Name] = $Item.FullName
        }
    }
    if ($Purpose -eq "Build") {
        $Root = [IO.Path]::GetFullPath($Repo).TrimEnd('\') + '\'
        if ($Values["NIKIO_RELEASE_KEYSTORE"].StartsWith($Root,[StringComparison]::OrdinalIgnoreCase)) { throw "Keystore must remain outside the repository." }
        if ($Values["NIKIO_WINDOWS_CERT_THUMBPRINT"] -notmatch '^[0-9a-fA-F]{40}$') { throw "Windows certificate thumbprint required." }
        if ($Values["NIKIO_RELEASE_TIMESTAMP_URL"] -notmatch '^https://[A-Za-z0-9:/._-]+$') { throw "Explicit HTTPS timestamp endpoint required." }
        $Uri = [Uri]$Values["NIKIO_RELEASE_TIMESTAMP_URL"]
        if (-not $Uri.IsAbsoluteUri -or $Uri.Scheme -ne "https" -or -not $Uri.Host -or $Uri.UserInfo -or $Uri.Query -or $Uri.Fragment) { throw "Invalid timestamp endpoint." }
        if ($Values["NIKIO_RELEASE_SIGNTOOL"] -match '["$]') { throw "Unsafe signing tool path." }
    }
}
function Read-NikioReleaseProfile([string]$Path = (Get-NikioReleaseProfilePath)) {
    if (-not (Test-Path -LiteralPath $Path)) { return $null }
    $Item = Get-NikioPlainFile $Path
    if ($Item.Length -gt 131072 -or $Item.Length -eq 0) { throw "Invalid encrypted signing profile." }
    Add-Type -AssemblyName System.Security
    $Plain = $null
    try {
        $Plain = [Security.Cryptography.ProtectedData]::Unprotect([IO.File]::ReadAllBytes($Item.FullName),$null,[Security.Cryptography.DataProtectionScope]::CurrentUser)
        $Object = [Text.Encoding]::UTF8.GetString($Plain) | ConvertFrom-Json -ErrorAction Stop
        if ($Object.schema -ne 1 -or -not $Object.values) { throw "Invalid signing profile schema." }
        $Values = @{}
        foreach ($Property in $Object.values.PSObject.Properties) {
            if ($Property.Name -notin (Get-NikioReleaseNames) -or $Property.Value -isnot [string]) { throw "Unknown signing profile setting." }
            $Values[$Property.Name] = $Property.Value
        }
        if ($Values.Count -ne @(Get-NikioReleaseNames).Count) { throw "Incomplete signing profile." }
        return $Values
    } catch { throw "Cannot read local encrypted signing profile; configure it again as the same Windows user." }
    finally { if ($Plain) { [Array]::Clear($Plain,0,$Plain.Length) } }
}
function Save-NikioReleaseProfile([hashtable]$Values,[string]$Repo,[string]$Path = (Get-NikioReleaseProfilePath)) {
    Test-NikioProfileValues $Values $Repo "Build"
    if ($Values.Count -ne @(Get-NikioReleaseNames).Count) { throw "Unexpected signing configuration fields." }
    $RepoRoot = [IO.Path]::GetFullPath($Repo).TrimEnd('\') + '\'
    $Path = [IO.Path]::GetFullPath($Path)
    if ($Path.StartsWith($RepoRoot,[StringComparison]::OrdinalIgnoreCase)) { throw "Signing profile must remain outside the checkout." }
    $Dir = Split-Path -Parent $Path
    New-Item -ItemType Directory -Force -Path $Dir | Out-Null
    $DirInfo = Get-Item -LiteralPath $Dir -Force
    if ($DirInfo.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw "Unexpected signing profile directory." }
    if (Test-Path -LiteralPath $Path) { $null = Get-NikioPlainFile $Path }
    Add-Type -AssemblyName System.Security
    $Plain = [Text.Encoding]::UTF8.GetBytes((@{schema=1;values=$Values} | ConvertTo-Json -Compress -Depth 3))
    $Temp = Join-Path $Dir (".release-profile-" + [Guid]::NewGuid().ToString("N"))
    try {
        $Encrypted = [Security.Cryptography.ProtectedData]::Protect($Plain,$null,[Security.Cryptography.DataProtectionScope]::CurrentUser)
        $Stream = [IO.File]::Open($Temp,[IO.FileMode]::CreateNew,[IO.FileAccess]::Write,[IO.FileShare]::None)
        try { $Stream.Write($Encrypted,0,$Encrypted.Length); $Stream.Flush($true) }
        finally { $Stream.Dispose() }
        Publish-NikioAtomicFile $Temp $Path
    } finally {
        [Array]::Clear($Plain,0,$Plain.Length)
        if (Test-Path -LiteralPath $Temp) { Remove-Item -LiteralPath $Temp -Force -ErrorAction SilentlyContinue }
    }
}
function Import-NikioReleaseProfile([string]$Repo,[ValidateSet("Build","Verify","Obs")][string]$Purpose,[string]$Path = (Get-NikioReleaseProfilePath)) {
    $Values = Read-NikioReleaseProfile $Path
    if ($null -eq $Values) {
        $Values = @{}
        foreach ($Name in (Get-NikioReleaseNames)) { $Values[$Name] = [Environment]::GetEnvironmentVariable($Name,"Process") }
    }
    Test-NikioProfileValues $Values $Repo $Purpose
    foreach ($Name in (Get-NikioReleasePurposeNames $Purpose)) { [Environment]::SetEnvironmentVariable($Name,$Values[$Name],"Process") }
    $Values.Clear()
}
function Clear-NikioSigningSecrets {
    foreach ($Name in @("NIKIO_RELEASE_STORE_PASSWORD","NIKIO_RELEASE_KEY_PASSWORD")) {
        [Environment]::SetEnvironmentVariable($Name,$null,"Process")
    }
}
function Find-NikioReleaseTools([hashtable]$Values) {
    if (-not $Values["NIKIO_RELEASE_JAVA"]) {
        $Candidates = @()
        if ($env:JAVA_HOME) { $Candidates += Join-Path $env:JAVA_HOME "bin\java.exe" }
        if ($env:ProgramFiles) { $Candidates += Join-Path $env:ProgramFiles "Android\Android Studio\jbr\bin\java.exe" }
        $Values["NIKIO_RELEASE_JAVA"] = [string]($Candidates | Where-Object { Test-Path -LiteralPath $_ -PathType Leaf } | Select-Object -First 1)
    }
    if (-not $Values["NIKIO_RELEASE_APKSIGNER_JAR"]) {
        $Roots = @(Get-NikioSdkCandidates)
        try {
            $Configured = Resolve-NikioAndroidSdk (Split-Path -Parent $PSScriptRoot)
            if ($Configured) { $Roots = @($Configured) + $Roots }
        } catch {}
        foreach ($Root in $Roots) {
            if (-not $Root) { continue }
            $Tools = Join-Path $Root "build-tools"
            $Candidate = Get-ChildItem -LiteralPath $Tools -Directory -ErrorAction SilentlyContinue |
                Where-Object { $_.Name -match '^\d+\.\d+\.\d+$' } |
                Sort-Object { [version]$_.Name } -Descending |
                ForEach-Object { Join-Path $_.FullName "lib\apksigner.jar" } |
                Where-Object { Test-Path -LiteralPath $_ -PathType Leaf } | Select-Object -First 1
            if ($Candidate) { $Values["NIKIO_RELEASE_APKSIGNER_JAR"] = [string]$Candidate; break }
        }
    }
    if (-not $Values["NIKIO_RELEASE_SIGNTOOL"]) {
        $ProgramFiles = [Environment]::GetEnvironmentVariable("ProgramFiles(x86)")
        if ($ProgramFiles) {
            $Kits = Join-Path $ProgramFiles "Windows Kits\10\bin"
            $Candidate = Get-ChildItem -LiteralPath $Kits -Directory -ErrorAction SilentlyContinue |
                Where-Object { $_.Name -match '^\d+\.\d+\.\d+\.\d+$' } |
                Sort-Object { [version]$_.Name } -Descending |
                ForEach-Object { Join-Path $_.FullName "x64\signtool.exe" } |
                Where-Object { Test-Path -LiteralPath $_ -PathType Leaf } | Select-Object -First 1
            if ($Candidate) { $Values["NIKIO_RELEASE_SIGNTOOL"] = [string]$Candidate }
        }
    }
}
