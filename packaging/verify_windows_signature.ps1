# Read-only Authenticode verification against an independently provisioned pin.
param([Parameter(Mandatory=$true)][string]$Path)
$ErrorActionPreference = "Stop"
try {
    if ($env:NIKIO_WINDOWS_CERT_SHA256 -notmatch '^[0-9a-fA-F]{64}$') { throw "Windows signer pin missing." }
    $File = Get-Item -LiteralPath $Path -ErrorAction Stop
    if ($File.PSIsContainer -or ($File.Attributes -band [IO.FileAttributes]::ReparsePoint)) { throw "Invalid signature input." }
    $Before = (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash
    $Signature = Get-AuthenticodeSignature -LiteralPath $Path
    if ($Signature.Status -ne "Valid" -or -not $Signature.SignerCertificate -or -not $Signature.TimeStamperCertificate) { throw "Trusted timestamped signature required." }
    $Hasher = [Security.Cryptography.SHA256]::Create()
    try { $Pin = ([BitConverter]::ToString($Hasher.ComputeHash($Signature.SignerCertificate.RawData))).Replace("-","").ToLowerInvariant() }
    finally { $Hasher.Dispose() }
    if ($Pin -cne $env:NIKIO_WINDOWS_CERT_SHA256.ToLowerInvariant() -or (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash -cne $Before) { throw "Signature pin or bytes mismatch." }
    exit 0
} catch { Write-Host "Windows signature check failed."; exit 1 }
