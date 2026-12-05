# Automatic local DEV camera preparation. Independent of production RELEASE and OBS plugins.
param([Parameter(Mandatory=$true)][ValidatePattern('^[0-9a-f]{40}$')][string]$ExpectedHead,[switch]$Install,[switch]$ProvisionToolchain)
$ErrorActionPreference = "Stop"
$Repo = Split-Path -Parent $PSScriptRoot
$Release = Join-Path $Repo "release"
$StatePath = Join-Path $Release "camera-setup.json"
. (Join-Path $PSScriptRoot "build_lock.ps1")
. (Join-Path $PSScriptRoot "atomic_file.ps1")
. (Join-Path $PSScriptRoot "camera_toolchain.ps1")
try { $Lease = Enter-NikioBuildLock $Repo } catch [IO.IOException] { exit 75 }
$Step = "dev"
$Hash = ""
$BuildError = ""
$ProbeExit = ""
$ProbeResult = ""
function Save-CameraState([string]$Status,[int]$Code) {
    $Temp = "$StatePath.tmp"
    @{sha=$ExpectedHead;status=$Status;step=$Step;code=$Code;dll_sha256=$Hash;build_error=$BuildError;probe_exit=$ProbeExit;probe_result=$ProbeResult;utc=[DateTime]::UtcNow.ToString("o")} |
        ConvertTo-Json -Compress | Set-Content -Encoding UTF8 -LiteralPath $Temp
    Publish-NikioAtomicFile $Temp $StatePath
}
function Set-CameraStep([string]$Name) {
    $script:Step=$Name
    $script:BuildError=""
    $script:ProbeExit=""
    $script:ProbeResult=""
    Save-CameraState "attempting" -1
    Write-Host "NIKIO_CAMERA $Name"
}
function Assert-CameraSource {
    $Head = & git -C $Repo rev-parse HEAD
    if ($LASTEXITCODE -ne 0 -or $Head -cne $ExpectedHead) { throw "Source changed; refresh DEV." }
    $Dirty = & git -C $Repo status --porcelain --untracked-files=no
    if ($LASTEXITCODE -ne 0 -or $Dirty) { throw "Clean source required." }
}
function Invoke-CameraProbe([string]$Probe,[ValidateSet("dll","registered")][string]$Mode,[string]$Dll="") {
    $Runner=Join-Path $PSScriptRoot "camera_probe_runner.py"
    $Arguments=@($Probe,$Mode)
    if ($Mode -eq "dll") { $Arguments+= $Dll }
    $Raw=& $Python $Runner @Arguments
    $RunnerCode=$LASTEXITCODE
    $Result=$Raw | ConvertFrom-Json
    if ($Result.result -notin @("ok","nonzero","missing-marker","timeout","launch-error")) { throw "Invalid COM probe result." }
    $script:ProbeResult=$Result.result
    if ($Result.exit_hex -cmatch '^[0-9A-F]{8}$') { $script:ProbeExit=$Result.exit_hex }
    Write-Host ("NIKIO_CAMERA_PROBE "+$script:ProbeResult+" exit=0x"+$script:ProbeExit)
    if ($RunnerCode -ne 0 -or $script:ProbeResult -cne "ok" -or $script:ProbeExit -cne "00000000") {
        throw ("Native COM probe: "+$script:ProbeResult+" / "+$script:ProbeExit)
    }
    Write-Host "PASS: NikioCam COM activation and 1080p60/30 + portrait caps (not video capture)"
}
function Invoke-NikioCameraCompile([string]$Mode) {
    $ErrorLog=Join-Path $Stage ("errors-"+$Mode+".log")
    & $MSBuild $Project "/p:NikioStage=$Stage" ("/p:NikioTest="+$Mode) /p:Configuration=Release /p:Platform=x64 /p:PlatformToolset=v143 ("/p:WindowsTargetPlatformVersion="+$SdkVersion) /nologo /m /fl ("/flp:logfile="+$ErrorLog+";errorsonly;encoding=UTF-8")
    $NativeExit=$LASTEXITCODE
    if ($NativeExit -ne 0) {
        if (Test-Path -LiteralPath $ErrorLog -PathType Leaf) {
            $Match=[regex]::Match([string](Get-Content -Raw -LiteralPath $ErrorLog),'\b(?:MSB|LNK|C)\d{4}\b')
            if ($Match.Success) { $script:BuildError=$Match.Value }
        }
        if ($script:BuildError) { Write-Host ("NIKIO_CAMERA_ERROR "+$script:BuildError) }
        throw ("Native compilation failed: "+$Mode+" / "+$script:BuildError+" / exit "+$NativeExit)
    }
}
function Test-CameraInstalled([string]$ExpectedHash) {
    try {
        $Id="{9BE4E87A-64FC-4C32-AF43-7921723D8C61}"
        $Server=(Get-Item -LiteralPath "HKLM:\SOFTWARE\Classes\CLSID\$Id\InprocServer32").GetValue("")
        $Device=Get-ItemProperty -LiteralPath "HKLM:\SOFTWARE\Classes\CLSID\{860BB310-5D01-11D0-BD3B-00A0C911CE86}\Instance\$Id"
        $Expected=Join-Path ([Environment]::GetFolderPath("ProgramFiles")) ("NikioCamVirtualCamera-"+$ExpectedHash+"\NikioCamVirtualCamera.dll")
        return ($Server -ceq $Expected -and $Device.FriendlyName -ceq "NikioCam" -and
            (Get-FileHash -LiteralPath $Expected -Algorithm SHA256).Hash.ToLowerInvariant() -ceq $ExpectedHash)
    } catch { return $false }
}
try {
    Set-CameraStep "dev"
    if (-not [Environment]::Is64BitProcess) { throw "NikioCam camera requires 64-bit Windows PowerShell." }
    Assert-CameraSource
    if (Test-Path -LiteralPath (Join-Path $Release "host-recovery.hold")) { Save-CameraState "deferred" 75; exit 75 }
    $Python = Join-Path $Repo "windows\receiver\.venv\Scripts\python.exe"
    $Dev = Get-Content -Raw -LiteralPath (Join-Path $Release "last-success-DEV.json") | ConvertFrom-Json
    if ($Dev.sha -cne $ExpectedHead) { throw "Current successful DEV required." }
    & $Python (Join-Path $PSScriptRoot "dev_completion.py") verify $Repo $ExpectedHead $Dev.version
    if ($LASTEXITCODE -ne 0) { throw "Current DEV evidence required." }
    Set-CameraStep "cache"
    $Source = Join-Path $Repo "virtual-camera"
    $BundleTool = Join-Path $PSScriptRoot "camera_bundle.py"
    $Key = & $Python $BundleTool key $Source
    if ($LASTEXITCODE -ne 0 -or $Key -cnotmatch '^[a-f0-9]{64}$') { throw "Camera source identity failed." }
    $Cache = Join-Path $Release "camera-bundles"
    $Bundle = Join-Path $Cache $Key
    if (Test-Path -LiteralPath $Bundle) {
        & $Python $BundleTool verify $Bundle $Key
        if ($LASTEXITCODE -ne 0) { throw "Cached camera bundle integrity failed; no execution." }
        Write-Host "Using verified local camera bundle."
    } else {
        Set-CameraStep "toolchain"
        $MSBuild=Find-NikioCameraMSBuild
        $SdkVersion=Find-NikioCameraSdkVersion
        if ((-not $MSBuild -or -not $SdkVersion) -and $ProvisionToolchain) {
            Set-CameraStep "toolchain-install"
            Install-NikioCameraToolchain $Release
            Set-CameraStep "toolchain"
            $MSBuild=Find-NikioCameraMSBuild
            $SdkVersion=Find-NikioCameraSdkVersion
        }
        if (-not $MSBuild) { throw "Complete VS 2022 v143 x64 toolchain unavailable. Use camera setup to approve Microsoft prerequisites." }
        if (-not $SdkVersion) { throw "Complete Windows SDK x64 unavailable. Use camera setup to approve Microsoft prerequisites." }
        Write-Host ("NIKIO_CAMERA_TOOLSET v143 SDK "+$SdkVersion)
        $Project = Join-Path $Source "NikioCamVirtualCamera.vcxproj"
        $Stage = Join-Path $Release ("virtual-camera-" + [Guid]::NewGuid().ToString("N"))
        New-Item -ItemType Directory -Path $Stage | Out-Null
        $Bin=Join-Path $Stage "bin"
        foreach ($Task in @(@{step="protocol";mode="true";exe="NikioCamProtocolTest.exe"},@{step="output";mode="output";exe="NikioCamOutputTest.exe"})) {
            Set-CameraStep $Task.step
            Invoke-NikioCameraCompile $Task.mode
            & (Join-Path $Bin $Task.exe)
            if ($LASTEXITCODE -ne 0) { throw "Native test failed." }
        }
        Set-CameraStep "baseclasses"
        & $Python (Join-Path $Source "fetch_baseclasses.py") (Join-Path $Stage "base")
        if ($LASTEXITCODE -ne 0) { throw "Pinned DirectShow source unavailable." }
        Set-CameraStep "native"
        Invoke-NikioCameraCompile "false"
        Set-CameraStep "probe-build"
        Invoke-NikioCameraCompile "probe"
        Set-CameraStep "probe-dll"
        Invoke-CameraProbe (Join-Path $Bin "NikioCamCameraProbe.exe") "dll" (Join-Path $Bin "NikioCamVirtualCamera.dll")
        Assert-CameraSource
        $CurrentKey = & $Python $BundleTool key $Source
        if ($LASTEXITCODE -ne 0 -or $CurrentKey -cne $Key) { throw "Camera source changed during compilation." }
        Set-CameraStep "publish"
        & $Python $BundleTool publish $Cache $Key $Bin
        if ($LASTEXITCODE -ne 0) { throw "Camera bundle publication failed." }
    }
    Set-CameraStep "probe-dll"
    & $Python $BundleTool verify $Bundle $Key
    if ($LASTEXITCODE -ne 0) { throw "Camera bundle verification failed." }
    $Dll=Join-Path $Bundle "NikioCamVirtualCamera.dll"
    $Probe=Join-Path $Bundle "NikioCamCameraProbe.exe"
    Invoke-CameraProbe $Probe "dll" $Dll
    $Hash=(Get-FileHash -LiteralPath $Dll -Algorithm SHA256).Hash.ToLowerInvariant()
    if (-not $Install) {
        $Step="publish"; Save-CameraState "built" 0; exit 0
    }
    Set-CameraStep "registration"
    Assert-CameraSource
    # Registration uses a new immutable hash-specific DLL; never replace a loaded
    # consumer's DLL or stop any capture client.
    if (-not (Test-CameraInstalled $Hash)) {
        $Setup=Join-Path $PSScriptRoot "install_virtual_camera_admin.ps1"
        $Args='-NoProfile -NonInteractive -ExecutionPolicy Bypass -File "' + $Setup + '" -Candidate "' + $Dll + '" -ExpectedHash ' + $Hash
        $Proc=Start-Process -FilePath (Join-Path $PSHOME "powershell.exe") -ArgumentList $Args -Verb RunAs -Wait -PassThru
        try {
            if ($Proc.ExitCode -eq 75) { Save-CameraState "deferred" 75; exit 75 }
            if ($Proc.ExitCode -ne 0) { throw "Camera registration not confirmed (code $($Proc.ExitCode))." }
        } finally { $Proc.Dispose() }
    }
    Set-CameraStep "enumeration"
    if (-not (Test-CameraInstalled $Hash)) { throw "Installed camera hash or registration mismatch." }
    Invoke-CameraProbe $Probe "registered"
    $Step="complete"
    Save-CameraState "ready" 0
    Write-Host "NikioCam COM activation and enumeration verified. Physical video test still required."
    exit 0
} catch {
    try { Save-CameraState "failed" 1 } catch { Write-Warning "Camera setup state unavailable." }
    Write-Host ("NikioCam camera setup failed ["+$Step+"]: "+$_.Exception.Message)
    exit 1
} finally {
    Exit-NikioBuildLock $Lease
    try { . (Join-Path $PSScriptRoot "builder_report.ps1"); Start-NikioReportWorker $Repo } catch {}
}
