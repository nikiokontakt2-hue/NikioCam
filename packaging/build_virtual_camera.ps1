# Independent DEV camera candidate. No production RELEASE or OBS plugin required.
param([ValidatePattern('^[0-9a-f]{40}$')][string]$ExpectedHead,[switch]$Install)
$ErrorActionPreference = "Stop"
$Repo = Split-Path -Parent $PSScriptRoot
. (Join-Path $PSScriptRoot "build_lock.ps1")
try { $Lease = Enter-NikioBuildLock $Repo } catch [IO.IOException] { exit 75 }
try {
    if (-not [Environment]::Is64BitProcess) { throw "NikioCam camera requires 64-bit Windows PowerShell." }
    $Head = & git -C $Repo rev-parse HEAD
    if ($LASTEXITCODE -ne 0 -or $Head -cne $ExpectedHead) { throw "Source changed; refresh DEV." }
    $Dirty = & git -C $Repo status --porcelain --untracked-files=no
    if ($LASTEXITCODE -ne 0 -or $Dirty) { throw "Clean source required." }
    $Python = Join-Path $Repo "windows\receiver\.venv\Scripts\python.exe"
    $Dev = Get-Content -Raw -LiteralPath (Join-Path $Repo "release\last-success-DEV.json") | ConvertFrom-Json
    if ($Dev.sha -cne $Head) { throw "Current successful DEV required." }
    & $Python (Join-Path $PSScriptRoot "dev_completion.py") verify $Repo $Head $Dev.version
    if ($LASTEXITCODE -ne 0) { throw "Current DEV evidence required." }
    $Vswhere = Join-Path ([Environment]::GetFolderPath("ProgramFilesX86")) "Microsoft Visual Studio\Installer\vswhere.exe"
    if (-not (Test-Path -LiteralPath $Vswhere -PathType Leaf)) { throw "Visual Studio C++ Build Tools unavailable; native camera candidate cannot be compiled." }
    $MSBuild = & $Vswhere -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -find 'MSBuild\**\Bin\MSBuild.exe' | Select-Object -First 1
    if (-not $MSBuild -or -not (Test-Path -LiteralPath $MSBuild -PathType Leaf)) { throw "MSBuild C++ toolchain unavailable." }
    $Source = Join-Path $Repo "virtual-camera"
    $Project = Join-Path $Source "NikioCamVirtualCamera.vcxproj"
    $Stage = Join-Path $Repo ("release\virtual-camera-" + [Guid]::NewGuid().ToString("N"))
    New-Item -ItemType Directory -Path $Stage | Out-Null
    Write-Host "NikioCam: test native frame protocol."
    & $MSBuild $Project "/p:NikioStage=$Stage" "/p:NikioTest=true" /p:Configuration=Release /p:Platform=x64 /nologo /m
    if ($LASTEXITCODE -ne 0) { throw "Native test compilation failed." }
    & (Join-Path $Stage "bin\NikioCamProtocolTest.exe")
    if ($LASTEXITCODE -ne 0) { throw "Native protocol test failed." }
    & $Python (Join-Path $Source "fetch_baseclasses.py") (Join-Path $Stage "base")
    if ($LASTEXITCODE -ne 0) { throw "Pinned DirectShow source unavailable." }
    Write-Host "NikioCam: build native system camera."
    & $MSBuild $Project "/p:NikioStage=$Stage" "/p:NikioTest=false" /p:Configuration=Release /p:Platform=x64 /nologo /m
    if ($LASTEXITCODE -ne 0) { throw "Native camera compilation failed." }
    $Dll = Join-Path $Stage "bin\NikioCamVirtualCamera.dll"
    $Hash = (Get-FileHash -LiteralPath $Dll -Algorithm SHA256).Hash.ToLowerInvariant()
    $Now = & git -C $Repo rev-parse HEAD
    if ($LASTEXITCODE -ne 0 -or $Now -cne $Head) { throw "Source changed during camera build." }
    $Dirty = & git -C $Repo status --porcelain --untracked-files=no
    if ($LASTEXITCODE -ne 0 -or $Dirty) { throw "Source changed during camera build." }
    Write-Host "Native camera candidate built: $Hash"
    if ($Install) {
        if (Get-Process -Name NikioCam,CamDroid,obs64,obs32 -ErrorAction SilentlyContinue) {
            Write-Host "Close OBS and NikioCam before camera registration. No process stopped."
            exit 75
        }
        $Setup = Join-Path $PSScriptRoot "install_virtual_camera_admin.ps1"
        $Args = '-NoProfile -NonInteractive -ExecutionPolicy Bypass -File "' + $Setup + '" -Candidate "' + $Dll + '" -ExpectedHash ' + $Hash
        $Proc = Start-Process -FilePath (Join-Path $PSHOME "powershell.exe") -ArgumentList $Args -Verb RunAs -Wait -PassThru
        if ($Proc.ExitCode -ne 0) { throw "Camera registration not confirmed (code $($Proc.ExitCode))." }
        Write-Host "Camera registration confirmed. Physical video test still required."
    }
} finally { Exit-NikioBuildLock $Lease }
