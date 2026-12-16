# Installs the Penny Review desktop shortcut from this repository checkout.
$ErrorActionPreference = "Stop"
try {
    $source = Join-Path $PSScriptRoot "PennyReview.ps1"
    if (-not (Test-Path $source)) { throw "PennyReview.ps1 must be beside this installer." }
    $targetDir = Join-Path $env:LOCALAPPDATA "PennyReview"
    New-Item -ItemType Directory -Force -Path $targetDir | Out-Null
    $target = Join-Path $targetDir "PennyReview.ps1"
    Copy-Item -Force $source $target
    $desktop = [Environment]::GetFolderPath("Desktop")
    $shortcutPath = Join-Path $desktop "Penny Review.lnk"
    $shell = New-Object -ComObject WScript.Shell
    $shortcut = $shell.CreateShortcut($shortcutPath)
    $shortcut.TargetPath = "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe"
    $shortcut.Arguments = ('-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "' + $target + '"')
    $shortcut.WorkingDirectory = $targetDir
    $shortcut.Description = "Connect to Penny on MacBookAI and open owner review."
    $shortcut.IconLocation = "$env:SystemRoot\System32\imageres.dll, -102"
    $shortcut.Save()
    Add-Type -AssemblyName PresentationFramework
    [System.Windows.MessageBox]::Show("Penny Review shortcut created on your desktop.", "Penny Review", "OK", "Information") | Out-Null
} catch {
    Add-Type -AssemblyName PresentationFramework
    [System.Windows.MessageBox]::Show($_.Exception.Message, "Penny Review installation failed", "OK", "Error") | Out-Null
    exit 1
}
