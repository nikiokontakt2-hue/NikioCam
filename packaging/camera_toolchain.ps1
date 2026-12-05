# Local developer-only prerequisite. Never called without explicit UI consent.
function Get-NikioCameraSdkVersion([string[]]$Roots) {
    $Versions = foreach ($Root in $Roots) {
        if (-not $Root -or -not (Test-Path -LiteralPath (Join-Path $Root "Include") -PathType Container)) { continue }
        foreach ($Dir in @(Get-ChildItem -LiteralPath (Join-Path $Root "Include") -Directory -ErrorAction SilentlyContinue)) {
            if ($Dir.Name -cnotmatch '^10\.0\.\d{4,6}\.\d{1,5}$') { continue }
            $Version=$Dir.Name
            $Complete=$true
            foreach ($File in @("Include\$Version\um\Windows.h","Include\$Version\um\dshow.h","Include\$Version\shared\guiddef.h","Include\$Version\ucrt\stdio.h","Lib\$Version\um\x64\strmiids.lib","Lib\$Version\um\x64\kernel32.lib","Lib\$Version\ucrt\x64\ucrt.lib","bin\$Version\x64\rc.exe")) {
                if (-not (Test-Path -LiteralPath (Join-Path $Root $File) -PathType Leaf)) { $Complete=$false; break }
            }
            if ($Complete) { $Version }
        }
    }
    return ($Versions | Sort-Object { [version]$_ } -Descending | Select-Object -First 1)
}
function Find-NikioCameraMSBuild {
    $Vswhere=Join-Path ([Environment]::GetFolderPath("ProgramFilesX86")) "Microsoft Visual Studio\Installer\vswhere.exe"
    if (-not (Test-Path -LiteralPath $Vswhere -PathType Leaf)) { return }
    $Roots=@(& $Vswhere -version '[17.0,18.0)' -products '*' -requires Microsoft.Component.MSBuild Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath)
    if ($LASTEXITCODE -ne 0) { return }
    foreach ($Root in $Roots) {
        if (-not $Root) { continue }
        $DefaultFile=Join-Path $Root "VC\Auxiliary\Build\Microsoft.VCToolsVersion.default.txt"
        $Targets=Join-Path $Root "MSBuild\Microsoft\VC\v170\Platforms\x64\PlatformToolsets\v143\Toolset.props"
        if (-not (Test-Path -LiteralPath $DefaultFile -PathType Leaf) -or -not (Test-Path -LiteralPath $Targets -PathType Leaf)) { continue }
        $Version=(Get-Content -Raw -LiteralPath $DefaultFile).Trim()
        if ($Version -cnotmatch '^14\.\d{2}\.\d{5}$') { continue }
        $Vc=Join-Path $Root "VC\Tools\MSVC\$Version"
        if (-not (Test-Path -LiteralPath (Join-Path $Vc "bin\Hostx64\x64\cl.exe") -PathType Leaf) -or
            -not (Test-Path -LiteralPath (Join-Path $Vc "bin\Hostx64\x64\link.exe") -PathType Leaf) -or
            -not (Test-Path -LiteralPath (Join-Path $Vc "lib\x64\libcmt.lib") -PathType Leaf)) { continue }
        $MsBuild=Join-Path $Root "MSBuild\Current\Bin\amd64\MSBuild.exe"
        if (-not (Test-Path -LiteralPath $MsBuild -PathType Leaf)) { continue }
        return $MsBuild
    }
}
function Find-NikioCameraSdkVersion {
    $Roots=@()
    foreach ($Key in @("HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows Kits\Installed Roots","HKLM:\SOFTWARE\Microsoft\Windows Kits\Installed Roots")) {
        try {
            $Value=(Get-ItemProperty -LiteralPath $Key -Name KitsRoot10 -ErrorAction Stop).KitsRoot10
            if ($Value) { $Roots+=$Value }
        } catch {}
    }
    $Roots+=(Join-Path ([Environment]::GetFolderPath("ProgramFilesX86")) "Windows Kits\10")
    return (Get-NikioCameraSdkVersion $Roots)
}
function Install-NikioCameraToolchain([string]$Release) {
    $Stage=Join-Path $Release ("camera-toolchain-"+[Guid]::NewGuid().ToString("N"))
    New-Item -ItemType Directory -Path $Stage -ErrorAction Stop | Out-Null
    $Bootstrap=Join-Path $Stage "vs_buildtools.exe"
    try {
        $OldProtocol=[Net.ServicePointManager]::SecurityProtocol
        try {
            [Net.ServicePointManager]::SecurityProtocol=$OldProtocol -bor [Net.SecurityProtocolType]::Tls12
            Invoke-WebRequest -UseBasicParsing -Uri "https://aka.ms/vs/17/release/vs_buildtools.exe" -OutFile $Bootstrap -TimeoutSec 120 -ErrorAction Stop
        } finally { [Net.ServicePointManager]::SecurityProtocol=$OldProtocol }
        $Item=Get-Item -LiteralPath $Bootstrap
        if ($Item.Length -le 0 -or $Item.Length -gt 32MB -or ($Item.Attributes -band [IO.FileAttributes]::ReparsePoint)) { throw "Invalid Microsoft installer file." }
        $Signature=Get-AuthenticodeSignature -LiteralPath $Bootstrap
        if ($Signature.Status -ne "Valid" -or -not $Signature.SignerCertificate -or
            $Signature.SignerCertificate.Subject -notmatch '(?i)(?:^|,\s*)O=Microsoft Corporation(?:,|$)') { throw "Microsoft installer signature not verified." }
        # The signed installer handles its own elevation. No forced restart and
        # no closing/terminating third-party apps by the builder.
        $Args='--wait --passive --norestart --add Microsoft.VisualStudio.Workload.VCTools --add Microsoft.VisualStudio.Component.VC.Tools.x86.x64 --add Microsoft.VisualStudio.Component.Windows11SDK.26100 --includeRecommended'
        $Vswhere=Join-Path ([Environment]::GetFolderPath("ProgramFilesX86")) "Microsoft Visual Studio\Installer\vswhere.exe"
        if (Test-Path -LiteralPath $Vswhere -PathType Leaf) {
            $Existing=& $Vswhere -latest -version '[17.0,18.0)' -products Microsoft.VisualStudio.Product.BuildTools -property installationPath
            if ($LASTEXITCODE -eq 0 -and $Existing -and $Existing -notmatch '["\r\n]') {
                $Args='modify --installPath "'+$Existing+'" '+$Args
            }
        }
        $Proc=Start-Process -FilePath $Bootstrap -ArgumentList $Args -Wait -PassThru
        try {
            if ($Proc.ExitCode -eq 3010) { throw "Microsoft installer requests restart; no restart performed." }
            if ($Proc.ExitCode -ne 0) { throw "Microsoft installer exit code $($Proc.ExitCode)." }
        } finally { $Proc.Dispose() }
    } finally { Remove-Item -LiteralPath $Stage -Recurse -Force -ErrorAction SilentlyContinue }
}
