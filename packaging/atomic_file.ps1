# Windows PowerShell 5.1 can coerce a null string argument to "".
# A real same-directory backup path keeps File.Replace atomic without that binder ambiguity.
function Publish-NikioAtomicFile([string]$Temp,[string]$Destination) {
    $Temp = [IO.Path]::GetFullPath($Temp)
    $Destination = [IO.Path]::GetFullPath($Destination)
    if ([IO.Path]::GetDirectoryName($Temp) -ine [IO.Path]::GetDirectoryName($Destination) -or $Temp -ieq $Destination) {
        throw "Atomic publication requires distinct files in the same directory."
    }
    if (-not (Test-Path -LiteralPath $Destination)) {
        [IO.File]::Move($Temp,$Destination)
        return
    }
    $Backup = Join-Path ([IO.Path]::GetDirectoryName($Destination)) (".nikio-replace-" + [Guid]::NewGuid().ToString("N") + ".bak")
    [IO.File]::Replace($Temp,$Destination,$Backup)
    # Only delete the backup after success; a failure leaves recovery material.
    Remove-Item -LiteralPath $Backup -Force -ErrorAction SilentlyContinue
}
