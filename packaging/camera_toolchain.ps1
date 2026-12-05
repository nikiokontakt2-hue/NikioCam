# Local developer-only prerequisite. Never called without explicit UI consent.
function Find-NikioCameraMSBuild {
    $Vswhere=Join-Path ([Environment]::GetFolderPath("ProgramFilesX86")) "Microsoft Visual Studio\Installer\vswhere.exe"
    if (-not (Test-Path -LiteralPath $Vswhere -PathType Leaf)) { return }
    $Found=& $Vswhere -latest -products '*' -requires Microsoft.Component.MSBuild Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -find 'MSBuild\**\Bin\MSBuild.exe' | Select-Object -First 1
    if ($LASTEXITCODE -eq 0 -and $Found -and (Test-Path -LiteralPath $Found -PathType Leaf)) { return $Found }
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
        $Proc=Start-Process -FilePath $Bootstrap -ArgumentList '--wait --passive --norestart --add Microsoft.VisualStudio.Workload.VCTools --includeRecommended' -Wait -PassThru
        try {
            if ($Proc.ExitCode -eq 3010) { throw "Microsoft installer requests restart; no restart performed." }
            if ($Proc.ExitCode -ne 0) { throw "Microsoft installer exit code $($Proc.ExitCode)." }
        } finally { $Proc.Dispose() }
    } finally { Remove-Item -LiteralPath $Stage -Recurse -Force -ErrorAction SilentlyContinue }
}
