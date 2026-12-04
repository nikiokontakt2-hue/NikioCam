# Explicit user-requested SDK setup. No admin, no silent license acceptance.
$ErrorActionPreference = "Stop"
$Repo = Split-Path -Parent $PSScriptRoot
. (Join-Path $PSScriptRoot "build_lock.ps1")
. (Join-Path $PSScriptRoot "android_sdk.ps1")
try { $Lease = Enter-NikioBuildLock $Repo } catch [IO.IOException] { exit 75 }
$Stage = $null
$Code = 1
$Step = "discover"
$Reason = "none"; $NativeCode = $null; $PackageId = ""; $Api = ""; $Missing = @(); $TranscriptStarted = $false
. (Join-Path $PSScriptRoot "builder_report.ps1")
$StatePath = Join-Path $Repo "release\sdk-setup.json"
function Save-SdkSetupState([string]$Status) {
    try { Write-NikioReportFile $StatePath (@{status=$Status;step=$Step;code=$Code;reason=$Reason;native_code=$NativeCode;package=$PackageId;api=$Api;missing=@($Missing)} | ConvertTo-Json -Compress) }
    catch { Write-Warning "Nie zapisano stanu konfiguracji SDK." }
}
try {
    try { Start-Transcript -LiteralPath (Join-Path $Repo "release\sdk-setup.log") -Force | Out-Null; $TranscriptStarted = $true } catch {}
    Save-SdkSetupState "running"
    Assert-NikioReceiverIdle
    Configure-Java
    $Api = Get-NikioCompileSdk $Repo
    $Sdk = Resolve-NikioAndroidSdk $Repo
    if (-not $Sdk) {
        $Configured = Get-NikioConfiguredSdk $Repo
        if ($Configured) {
            Write-Host "Istniejacy local.properties wskazuje SDK: $Configured"
            if ((Read-Host "Przygotowac SDK w tym katalogu? [y/N]") -notmatch '^(y|yes|t|tak)$') { throw "Zachowano konfiguracje bez zmian." }
            $Sdk = $Configured
        } else { $Sdk = Join-Path $env:LOCALAPPDATA "Android\Sdk" }
    }
    $Missing = @(Get-NikioSdkMissing $Sdk $Api)
    Save-SdkSetupState "running"
    if (-not $Missing.Count) {
        Set-NikioSdkEnvironment $Repo $Sdk
        Write-Host "Android SDK gotowy. DEV zostanie ponowiony."
        $Step = "complete"; $Code = 0
        exit 0
    }
    if ([IO.Path]::GetPathRoot($Sdk) -ieq $Sdk.TrimEnd("\") + "\") { throw "SDK nie moze wskazywac katalogu glownego dysku." }
    New-Item -ItemType Directory -Force -Path $Sdk | Out-Null
    $Tools = Join-Path $Sdk "cmdline-tools"
    $Manager = Find-NikioSdkManager $Sdk
    if (-not $Manager) {
        # Exact Windows command-line tools release and independent published SHA256.
        # Source: https://developer.android.com/studio/ (2026-12-04).
        $Step = "download"; Save-SdkSetupState "running"
        $Package = "commandlinetools-win-15859902_latest.zip"
        $Expected = "90ae805d20434428bffcb699c290860f19bb5f66a67e6b330067e3de801fb04a"
        $Stage = Join-Path $Sdk (".nikio-sdk-" + [Guid]::NewGuid().ToString("N"))
        New-Item -ItemType Directory -Path $Stage | Out-Null
        $Zip = Join-Path $Stage $Package
        Write-Host "Pobieranie oficjalnych Android Command-line Tools..."
        [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
        Invoke-WebRequest -UseBasicParsing -Uri ("https://dl.google.com/android/repository/" + $Package) -OutFile $Zip -TimeoutSec 600 -MaximumRedirection 0
        if ((Get-FileHash -LiteralPath $Zip -Algorithm SHA256).Hash.ToLowerInvariant() -cne $Expected) {
            $Reason = "checksum"
            throw "Suma kontrolna pakietu Google jest niezgodna. Nie uruchomiono narzedzi."
        }
        $Step = "extract"; Save-SdkSetupState "running"
        $Extract = Join-Path $Stage "unpacked"
        Expand-Archive -LiteralPath $Zip -DestinationPath $Extract
        $Source = Join-Path $Extract "cmdline-tools"
        if (-not (Test-Path -LiteralPath (Join-Path $Source "bin\sdkmanager.bat") -PathType Leaf)) { throw "Nieprawidlowe archiwum narzedzi." }
        New-Item -ItemType Directory -Force -Path $Tools | Out-Null
        $Dest = Join-Path $Tools "nikio-15859902"
        if (Test-Path -LiteralPath $Dest) { throw "Istniejace narzedzia niepelne. Nie nadpisano katalogu." }
        [IO.Directory]::Move($Source,$Dest)
        $Manager = Join-Path $Dest "bin\sdkmanager.bat"
    }
    $env:ANDROID_HOME = $Sdk; $env:ANDROID_SDK_ROOT = $Sdk
    $Step = "packages"; Save-SdkSetupState "running"
    Write-Host "Instalacja pakietow: $($Missing -join ', ')"
    Write-Host "Przeczytaj licencje Google i zaakceptuj je tylko jesli wyrazasz zgode."
    # Install independently, retaining verified partial progress and the precise failing package.
    # Interactive sdkmanager owns the license prompts. Never pipe yes or forge license files.
    foreach ($PackageId in @($Missing)) {
        $NativeCode = $null
        Save-SdkSetupState "running"
        Write-Host "SDK: $PackageId"
        $PackageFile = New-NikioSdkPackageFile (Join-Path $Repo "release") $PackageId $Api
        try {
            & $Manager "--sdk_root=$Sdk" "--channel=0" "--package_file=$PackageFile"
            $NativeCode = $LASTEXITCODE
        } finally {
            Remove-Item -LiteralPath $PackageFile -Force -ErrorAction SilentlyContinue
        }
        $Missing = @(Get-NikioSdkMissing $Sdk $Api)
        if ($NativeCode -ne 0) { $Reason = "manager-exit"; throw "Instalacja $PackageId zakonczona bledem: $NativeCode." }
        if ($PackageId -in $Missing) { $Reason = "package-missing"; throw "Pakiet $PackageId nadal nie jest kompletny. Sprawdz komunikat sdkmanager powyzej." }
    }
    $PackageId = ""
    if ($Missing.Count) { $Reason = "package-missing"; throw "Nie wszystkie wymagane pakiety SDK zostaly zainstalowane." }
    $Step = "configure"
    Set-NikioSdkEnvironment $Repo $Sdk
    Write-Host "Android SDK gotowy. DEV zostanie ponowiony."
    $Step = "complete"; $Code = 0
} catch [System.OperationCanceledException] { $Code = 75 }
catch {
    if ($Reason -eq "none") { $Reason = "exception" }
    Write-Host ("SDK ERROR [" + $Step + "]: " + $_.Exception.Message) -ForegroundColor Red
    Save-SdkSetupState "failed"
    [void](Read-Host "Enter zamyka konfigurator")
} finally {
    if ($Stage -and (Test-Path -LiteralPath $Stage)) { Remove-Item -LiteralPath $Stage -Recurse -Force -ErrorAction SilentlyContinue }
    Save-SdkSetupState $(if ($Code -eq 0) {"ready"} elseif ($Code -eq 75) {"deferred"} else {"failed"})
    if ($TranscriptStarted) { try { Stop-Transcript | Out-Null } catch {} }
    Exit-NikioBuildLock $Lease
    try { Start-NikioReportWorker $Repo } catch {}
}
exit $Code
