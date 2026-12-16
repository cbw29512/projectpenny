# Install the Penny Review desktop shortcut.
$ErrorActionPreference = "Stop"

try {
    $launcher = Join-Path $PSScriptRoot "PennyReview.ps1"
    if (-not (Test-Path -LiteralPath $launcher -PathType Leaf)) {
        throw "PennyReview.ps1 must be in the same folder as this installer."
    }

    $desktop = [Environment]::GetFolderPath("Desktop")
    if ([string]::IsNullOrWhiteSpace($desktop) -or -not (Test-Path -LiteralPath $desktop)) {
        throw "Windows did not return a valid Desktop folder."
    }

    $shortcutPath = Join-Path $desktop "Penny Review.lnk"
    $powershell = Join-Path $env:SystemRoot "System32\WindowsPowerShell\v1.0\powershell.exe"
    if (-not (Test-Path -LiteralPath $powershell)) {
        throw "Windows PowerShell executable was not found."
    }

    $shell = New-Object -ComObject WScript.Shell
    try {
        $shortcut = $shell.CreateShortcut($shortcutPath)
        $shortcut.TargetPath = $powershell
        $shortcut.Arguments = '-NoProfile -ExecutionPolicy Bypass -File "' + $launcher + '"'
        $shortcut.WorkingDirectory = $PSScriptRoot
        $shortcut.Description = "Connect to Penny on MacBookAI and review finished videos."
        $shortcut.IconLocation = "$env:SystemRoot\System32\shell32.dll,220"
        $shortcut.Save()
    }
    finally {
        if ($null -ne $shortcut) {
            [void][Runtime.InteropServices.Marshal]::ReleaseComObject($shortcut)
        }
        if ($null -ne $shell) {
            [void][Runtime.InteropServices.Marshal]::ReleaseComObject($shell)
        }
    }

    Write-Host "Desktop shortcut installed: $shortcutPath"
    Write-Host "Double-click Penny Review to connect and open the review queue."
}
catch {
    Write-Error ("Penny Review shortcut installation failed: " + $_.Exception.Message)
    exit 1
}
