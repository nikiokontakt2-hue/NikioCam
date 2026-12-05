# Load actual WPF layout on STA, without showing a window or starting a worker.
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName PresentationFramework,PresentationCore,WindowsBase
$Xaml = [xml][IO.File]::ReadAllText((Join-Path $PSScriptRoot "builder_ui.xaml"))
$Reader = [Xml.XmlNodeReader]::new($Xaml)
try { $Window = [Windows.Markup.XamlReader]::Load($Reader) } finally { $Reader.Close() }
try {
    if ($Window.Title -cne "BUILDER (NikioCam)") { throw "Unexpected WPF window." }
    $Gui = Get-Content -Raw -LiteralPath (Join-Path $PSScriptRoot "builder_gui.ps1")
    $Match = [regex]::Match($Gui,'(?m)^\s*foreach \(\$Name in @\(([^)\r\n]+)\)\) \{')
    if (-not $Match.Success) { throw "Missing control binding list." }
    $Names = @([regex]::Matches($Match.Groups[1].Value,'"([A-Za-z][A-Za-z0-9]*)"') | ForEach-Object { $_.Groups[1].Value })
    if ($Names.Count -lt 40) { throw "Incomplete builder control inventory." }
    foreach ($Name in $Names) { if (-not $Window.FindName($Name)) { throw "Missing layout control $Name" } }
    foreach ($Name in @("AutoReleaseButton","ReportButton")) { if ($Window.FindName($Name) -isnot [Windows.Controls.CheckBox]) { throw "Checkbox contract: $Name" } }
    foreach ($Name in @("Progress","ReleaseProgress")) { if ($Window.FindName($Name) -isnot [Windows.Controls.ProgressBar]) { throw "Progress contract: $Name" } }
    if ($Window.FindName("Log") -isnot [Windows.Controls.TextBox]) { throw "Log contract." }
    $Panel = $Window.FindName("CameraSetupValue").Parent
    if ($Panel.Children.IndexOf($Window.FindName("CameraSetupValue")) -ge $Panel.Children.IndexOf($Window.FindName("VersionValue")) -or $Panel.Children.IndexOf($Window.FindName("CameraSetupButton")) -ge $Panel.Children.IndexOf($Window.FindName("VersionValue"))) { throw "Camera setup must be visible above the version details." }
    Write-Host "PASS: WPF layout loaded without showing, $($Names.Count) bound controls."
} finally { $Window.Close() }
