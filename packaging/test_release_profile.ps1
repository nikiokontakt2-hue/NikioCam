# Windows-only isolated DPAPI fixture; no real certificates, credentials or registry writes.
$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "release_profile.ps1")
$Root = Join-Path ([IO.Path]::GetTempPath()) ("nikio-profile-test-" + [Guid]::NewGuid().ToString("N"))
$Repo = Join-Path $Root "checkout"
$Path = Join-Path $Root "profile.dpapi"
New-Item -ItemType Directory -Path $Root,$Repo | Out-Null
$Previous = @{}
foreach ($Name in (Get-NikioReleaseNames)) { $Previous[$Name] = [Environment]::GetEnvironmentVariable($Name,"Process") }
$script:Cases = 0
function Assert-Profile($Condition,[string]$Label) {
    if (-not $Condition) { throw "Release profile test failed: $Label" }
    $script:Cases++
}
function Assert-Rejected([scriptblock]$Operation,[string]$Label) {
    $Rejected = $false
    try { & $Operation } catch { $Rejected = $true }
    Assert-Profile $Rejected $Label
}
try {
    $Values = @{}
    foreach ($Name in (Get-NikioReleaseNames)) { $Values[$Name] = "fixture" }
    foreach ($Name in @("NIKIO_RELEASE_JAVA","NIKIO_RELEASE_APKSIGNER_JAR","NIKIO_RELEASE_SIGNTOOL","NIKIO_RELEASE_KEYSTORE")) {
        $Values[$Name] = Join-Path $Root ($Name + ".fixture")
        [IO.File]::WriteAllText($Values[$Name],"fixture only")
    }
    $Values["NIKIO_RELEASE_STORE_PASSWORD"] = "fixture-secret-not-a-real-password"
    $Values["NIKIO_RELEASE_KEY_PASSWORD"] = "fixture-key-not-a-real-password"
    $Values["NIKIO_RELEASE_CERT_SHA256"] = "a"*64
    $Values["NIKIO_WINDOWS_CERT_SHA256"] = "b"*64
    $Values["NIKIO_WINDOWS_CERT_THUMBPRINT"] = "c"*40
    $Values["NIKIO_RELEASE_TIMESTAMP_URL"] = "https://timestamp.example.test"
    Assert-Profile ($null -eq (Read-NikioReleaseProfile $Path)) "missing profile"
    Save-NikioReleaseProfile $Values $Repo $Path
    $Actual = Read-NikioReleaseProfile $Path
    foreach ($Name in (Get-NikioReleaseNames)) { Assert-Profile ($Actual[$Name] -ceq $Values[$Name]) "round trip $Name" }
    $Raw = [Text.Encoding]::UTF8.GetString([IO.File]::ReadAllBytes($Path))
    Assert-Profile (-not $Raw.Contains($Values["NIKIO_RELEASE_STORE_PASSWORD"])) "password not cleartext on disk"
    Clear-NikioSigningSecrets
    Import-NikioReleaseProfile $Repo "Verify" $Path
    Assert-Profile (-not $env:NIKIO_RELEASE_STORE_PASSWORD -and -not $env:NIKIO_RELEASE_KEY_PASSWORD) "verification never loads passwords"
    Assert-Profile ($env:NIKIO_WINDOWS_CERT_SHA256 -ceq $Values["NIKIO_WINDOWS_CERT_SHA256"]) "verification loads pin"
    Import-NikioReleaseProfile $Repo "Build" $Path
    Assert-Profile ($env:NIKIO_RELEASE_KEY_PASSWORD -ceq $Values["NIKIO_RELEASE_KEY_PASSWORD"]) "build loads password"
    Clear-NikioSigningSecrets
    Assert-Profile (-not $env:NIKIO_RELEASE_KEY_PASSWORD) "password cleared"
    $Invalid = $Values.Clone()
    $Invalid["NIKIO_RELEASE_CERT_SHA256"] = "bad"
    Assert-Rejected { Save-NikioReleaseProfile $Invalid $Repo $Path } "invalid pin"
    Assert-Profile ((Read-NikioReleaseProfile $Path)["NIKIO_RELEASE_CERT_SHA256"] -ceq $Values["NIKIO_RELEASE_CERT_SHA256"]) "old profile preserved"
    Assert-Rejected { Save-NikioReleaseProfile $Values $Repo (Join-Path $Repo "profile.dpapi") } "profile outside checkout"
    $Invalid = $Values.Clone()
    $Invalid["NIKIO_RELEASE_TIMESTAMP_URL"] = "http://timestamp.example.test"
    Assert-Rejected { Save-NikioReleaseProfile $Invalid $Repo $Path } "HTTPS timestamp only"
    $Invalid = $Values.Clone()
    $Invalid["NIKIO_RELEASE_KEYSTORE"] = Join-Path $Repo "bad-keystore"
    [IO.File]::WriteAllText($Invalid["NIKIO_RELEASE_KEYSTORE"],"fixture")
    Assert-Rejected { Save-NikioReleaseProfile $Invalid $Repo $Path } "keystore outside checkout"
    $Values["NIKIO_RELEASE_KEY_ALIAS"] = "replacement"
    Save-NikioReleaseProfile $Values $Repo $Path
    Assert-Profile ((Read-NikioReleaseProfile $Path)["NIKIO_RELEASE_KEY_ALIAS"] -ceq "replacement") "atomic replacement"
    [IO.File]::WriteAllBytes($Path,[byte[]]@(1,2,3))
    Assert-Rejected { Read-NikioReleaseProfile $Path } "corrupt profile fails closed"
    Write-Host "PASS: $script:Cases local release profile assertions."
} finally {
    foreach ($Name in $Previous.Keys) { [Environment]::SetEnvironmentVariable($Name,$Previous[$Name],"Process") }
    Remove-Item -LiteralPath $Root -Recurse -Force -ErrorAction SilentlyContinue
}
