$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "builder_remote.ps1")
$sha = "0123456789abcdef0123456789abcdef01234567"
if ((ConvertFrom-NikioRemoteHead "$sha`trefs/heads/main`r`n") -cne $sha) { throw "Valid remote SHA rejected." }
$bad = @("", "not-a-sha", "$sha refs/heads/dev", "$sha refs/heads/main`nextra", "$($sha.ToUpperInvariant()) refs/heads/main")
foreach ($item in $bad) {
    $rejected = $false
    try { [void](ConvertFrom-NikioRemoteHead $item) } catch { $rejected = $true }
    if (-not $rejected) { throw "Invalid remote response accepted." }
}
Write-Host "PASS: 6 remote SHA parser cases (no network)."
