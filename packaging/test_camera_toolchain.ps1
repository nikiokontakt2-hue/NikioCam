# Synthetic SDK tree: the newest directory alone is not proof of completeness.
$ErrorActionPreference="Stop"
. (Join-Path $PSScriptRoot "camera_toolchain.ps1")
$Root=Join-Path ([IO.Path]::GetTempPath()) ("nikio-sdk-fixture-"+[Guid]::NewGuid().ToString("N"))
try {
    New-Item -ItemType Directory -Path $Root | Out-Null
    function Add-Sdk([string]$Version,[bool]$Complete) {
        $Files=@("Include\$Version\um\Windows.h","Include\$Version\um\dshow.h","Include\$Version\shared\guiddef.h","Include\$Version\ucrt\stdio.h","Lib\$Version\um\x64\strmiids.lib","Lib\$Version\um\x64\kernel32.lib","Lib\$Version\ucrt\x64\ucrt.lib","bin\$Version\x64\rc.exe")
        if (-not $Complete) { $Files=$Files[0..5] }
        foreach ($File in $Files) {
            $Path=Join-Path $Root $File
            New-Item -ItemType Directory -Path (Split-Path -Parent $Path) -Force | Out-Null
            New-Item -ItemType File -Path $Path -Force | Out-Null
        }
    }
    Add-Sdk "10.0.22621.0" $true
    Add-Sdk "10.0.26100.0" $false
    if ((Get-NikioCameraSdkVersion @($Root)) -cne "10.0.22621.0") { throw "Partial newer SDK was preferred." }
    Add-Sdk "10.0.26100.0" $true
    if ((Get-NikioCameraSdkVersion @($Root)) -cne "10.0.26100.0") { throw "Newest complete SDK was not selected." }
    if (Get-NikioCameraSdkVersion @((Join-Path $Root "missing"))) { throw "Missing SDK falsely accepted." }
    Write-Host "PASS: complete x64 Windows SDK selection."
} finally { Remove-Item -LiteralPath $Root -Recurse -Force -ErrorAction SilentlyContinue }
