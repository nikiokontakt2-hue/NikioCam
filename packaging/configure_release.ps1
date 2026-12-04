# User-directed local configuration; separate process, no build or install.
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
[Windows.Forms.Application]::EnableVisualStyles()
. (Join-Path $PSScriptRoot "release_profile.ps1")
$Repo = Split-Path -Parent $PSScriptRoot
$Values = @{}
try {
    $Existing = Read-NikioReleaseProfile
    foreach ($Name in (Get-NikioReleaseNames)) {
        $Values[$Name] = if ($Existing) { [string]$Existing[$Name] } else { [string][Environment]::GetEnvironmentVariable($Name,"Process") }
    }
} catch {
    if ([Windows.Forms.MessageBox]::Show("Nie mozna odczytac lokalnego profilu. Wprowadz nowy? Stary zostanie zachowany do udanego zapisu.","NikioCam","YesNo") -ne "Yes") { exit 1 }
    foreach ($Name in (Get-NikioReleaseNames)) { $Values[$Name] = "" }
}
Find-NikioReleaseTools $Values
$Labels = [ordered]@{
    NIKIO_RELEASE_JAVA = "Java (java.exe)"
    NIKIO_RELEASE_APKSIGNER_JAR = "Android apksigner.jar"
    NIKIO_RELEASE_SIGNTOOL = "Windows signtool.exe"
    NIKIO_RELEASE_KEYSTORE = "Keystore APK poza repo"
    NIKIO_RELEASE_KEY_ALIAS = "Alias klucza APK"
    NIKIO_RELEASE_STORE_PASSWORD = "Haslo keystore"
    NIKIO_RELEASE_KEY_PASSWORD = "Haslo klucza"
    NIKIO_RELEASE_CERT_SHA256 = "Niezalezny SHA256 certyfikatu APK"
    NIKIO_WINDOWS_CERT_THUMBPRINT = "Thumbprint certyfikatu Windows (SHA1)"
    NIKIO_WINDOWS_CERT_SHA256 = "Niezalezny SHA256 certyfikatu Windows"
    NIKIO_RELEASE_TIMESTAMP_URL = "Adres HTTPS timestamp"
}
$Form = New-Object Windows.Forms.Form
$Form.Text = "NikioCam - konfiguracja podpisanego RELEASE"
$Form.Size = [Drawing.Size]::new(970,630)
$Form.MinimumSize = [Drawing.Size]::new(780,480)
$Form.StartPosition = "CenterScreen"
$Form.AutoScaleMode = "Dpi"
$Root = New-Object Windows.Forms.TableLayoutPanel
$Root.Dock = "Fill"; $Root.ColumnCount = 1; $Root.RowCount = 3
$Root.Padding = [Windows.Forms.Padding]::new(12)
[void]$Root.RowStyles.Add([Windows.Forms.RowStyle]::new("Absolute",76))
[void]$Root.RowStyles.Add([Windows.Forms.RowStyle]::new("Percent",100))
[void]$Root.RowStyles.Add([Windows.Forms.RowStyle]::new("Absolute",46))
$Info = New-Object Windows.Forms.Label
$Info.Dock = "Fill"
$Info.Text = "Uzyj istniejacego produkcyjnego klucza APK oraz certyfikatu Windows z kluczem prywatnym w magazynie CurrentUser\My. Odciski SHA256 musza pochodzic z niezaleznego zaufanego zrodla. Narzedzia lokalne sa proponowane automatycznie. Profil jest szyfrowany DPAPI dla tego konta Windows; nic nie jest wysylane do GitHub."
$Root.Controls.Add($Info,0,0)
$Scroll = New-Object Windows.Forms.Panel
$Scroll.Dock = "Fill"; $Scroll.AutoScroll = $true
$Table = New-Object Windows.Forms.TableLayoutPanel
$Table.Dock = "Top"; $Table.AutoSize = $true; $Table.ColumnCount = 3
[void]$Table.ColumnStyles.Add([Windows.Forms.ColumnStyle]::new("Absolute",270))
[void]$Table.ColumnStyles.Add([Windows.Forms.ColumnStyle]::new("Percent",100))
[void]$Table.ColumnStyles.Add([Windows.Forms.ColumnStyle]::new("Absolute",95))
$Inputs = @{}
$Row = 0
foreach ($Name in $Labels.Keys) {
    $Label = New-Object Windows.Forms.Label
    $Label.Text = $Labels[$Name]; $Label.Dock = "Fill"; $Label.TextAlign = "MiddleLeft"
    $Box = New-Object Windows.Forms.TextBox
    $Box.Dock = "Fill"; $Box.MaxLength = 4096; $Box.Text = [string]$Values[$Name]
    if ($Name -in @("NIKIO_RELEASE_STORE_PASSWORD","NIKIO_RELEASE_KEY_PASSWORD")) { $Box.UseSystemPasswordChar = $true; $Box.ShortcutsEnabled = $false }
    $Inputs[$Name] = $Box
    [void]$Table.RowStyles.Add([Windows.Forms.RowStyle]::new("Absolute",34))
    $Table.Controls.Add($Label,0,$Row); $Table.Controls.Add($Box,1,$Row)
    if ($Name -in @("NIKIO_RELEASE_JAVA","NIKIO_RELEASE_APKSIGNER_JAR","NIKIO_RELEASE_SIGNTOOL","NIKIO_RELEASE_KEYSTORE")) {
        $Browse = New-Object Windows.Forms.Button
        $Browse.Text = "Wybierz"; $Browse.Dock = "Fill"; $Browse.Tag = $Name
        $Browse.Add_Click({
            param($Sender,$EventArgs)
            $Dialog = New-Object Windows.Forms.OpenFileDialog
            try {
                $Dialog.CheckFileExists = $true
                $Dialog.Filter = switch ($Sender.Tag) {
                    "NIKIO_RELEASE_APKSIGNER_JAR" { "JAR|*.jar" }
                    "NIKIO_RELEASE_KEYSTORE" { "Keystore|*.jks;*.keystore;*.p12;*.pfx|Wszystkie pliki|*.*" }
                    default { "EXE|*.exe" }
                }
                if ($Dialog.ShowDialog($Form) -eq [Windows.Forms.DialogResult]::OK) { $Inputs[[string]$Sender.Tag].Text = $Dialog.FileName }
            } finally { $Dialog.Dispose() }
        })
        $Table.Controls.Add($Browse,2,$Row)
    }
    $Row++
}
$Scroll.Controls.Add($Table)
$Root.Controls.Add($Scroll,0,1)
$Buttons = New-Object Windows.Forms.FlowLayoutPanel
$Buttons.Dock = "Fill"
$Save = New-Object Windows.Forms.Button
$Save.Text = "Zapisz profil"; $Save.Width = 150; $Save.Height = 34
$Cancel = New-Object Windows.Forms.Button
$Cancel.Text = "Anuluj"; $Cancel.Width = 120; $Cancel.Height = 34
$Cancel.DialogResult = [Windows.Forms.DialogResult]::Cancel
$Buttons.Controls.Add($Save); $Buttons.Controls.Add($Cancel)
$Root.Controls.Add($Buttons,0,2); $Form.Controls.Add($Root)
$Form.CancelButton = $Cancel
$Save.Add_Click({
    try {
        foreach ($Name in $Labels.Keys) {
            $Values[$Name] = if ($Name -in @("NIKIO_RELEASE_STORE_PASSWORD","NIKIO_RELEASE_KEY_PASSWORD")) { $Inputs[$Name].Text } else { $Inputs[$Name].Text.Trim() }
        }
        Save-NikioReleaseProfile $Values $Repo
        [void][Windows.Forms.MessageBox]::Show("Zapisano szyfrowany profil. Podpisy zostana zweryfikowane podczas RELEASE; zapis nie oznacza PASS.","NikioCam")
        $Form.DialogResult = [Windows.Forms.DialogResult]::OK
        $Form.Close()
    } catch { [void][Windows.Forms.MessageBox]::Show($_.Exception.Message,"NikioCam - konfiguracja") }
})
try { [void]$Form.ShowDialog() }
finally {
    foreach ($Name in $Inputs.Keys) { $Inputs[$Name].Clear() }
    $Values.Clear()
    $Form.Dispose()
}
