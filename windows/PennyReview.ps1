# Penny Review desktop launcher.
# Requires Windows OpenSSH and key-based SSH access to spare@192.168.50.50.
$ErrorActionPreference = "Stop"
$HostName = "spare@192.168.50.50"
$LocalPort = 8789
$RemotePort = 18789
$Url = "http://127.0.0.1:$LocalPort/"
$StateDir = Join-Path $env:LOCALAPPDATA "PennyReview"
$LogPath = Join-Path $StateDir "tunnel.log"

function Test-Port([int]$Port) {
    try {
        $client = New-Object System.Net.Sockets.TcpClient
        $result = $client.BeginConnect("127.0.0.1", $Port, $null, $null)
        $ok = $result.AsyncWaitHandle.WaitOne(500)
        if ($ok -and $client.Connected) { $client.EndConnect($result); $client.Close(); return $true }
        $client.Close()
        return $false
    } catch { return $false }
}

try {
    New-Item -ItemType Directory -Force -Path $StateDir | Out-Null
    $ssh = (Get-Command ssh.exe -ErrorAction Stop).Source
    if (-not (Test-Port $LocalPort)) {
        $arguments = @(
            "-N",
            "-L", "127.0.0.1:$LocalPort" + ":127.0.0.1:$RemotePort",
            "-o", "BatchMode=yes",
            "-o", "ExitOnForwardFailure=yes",
            "-o", "ServerAliveInterval=30",
            "-o", "ServerAliveCountMax=3",
            "-o", "ConnectTimeout=8",
            $HostName
        )
        $process = Start-Process -FilePath $ssh -ArgumentList $arguments -WindowStyle Hidden -PassThru -RedirectStandardError $LogPath
        $ready = $false
        for ($i = 0; $i -lt 30; $i++) {
            Start-Sleep -Milliseconds 300
            if (Test-Port $LocalPort) { $ready = $true; break }
            if ($process.HasExited) { break }
        }
        if (-not $ready) {
            if (-not $process.HasExited) { Stop-Process -Id $process.Id -Force -ErrorAction SilentlyContinue }
            $detail = if (Test-Path $LogPath) { Get-Content $LogPath -Raw } else { "No SSH diagnostic was produced." }
            throw ("Could not connect to the Penny tunnel on the NucBox. Verify SSH key access to spare@192.168.50.50 and that the MacBook tunnel service is running." + [Environment]::NewLine + $detail)
        }
    }
    Start-Process $Url
} catch {
    Add-Type -AssemblyName PresentationFramework
    [System.Windows.MessageBox]::Show($_.Exception.Message, "Penny Review — Connection failed", "OK", "Error") | Out-Null
    exit 1
}
