# Penny Review desktop launcher.
# Requires Windows OpenSSH and key-based SSH access to spare@192.168.50.50.
$ErrorActionPreference = "Stop"
$HostName = "spare@192.168.50.50"
$LocalPort = 8789
$RemotePort = 18789
$Url = "http://127.0.0.1:$LocalPort/"
$StateDir = Join-Path $env:LOCALAPPDATA "PennyReview"
$LogPath = Join-Path $StateDir "tunnel.log"

function Test-ReviewEndpoint {
    try {
        $request = [System.Net.HttpWebRequest]::Create($Url)
        $request.Method = "GET"
        $request.AllowAutoRedirect = $false
        $request.Proxy = $null
        $request.Timeout = 1200
        $request.ReadWriteTimeout = 1200
        try {
            $response = $request.GetResponse()
            $status = [int]$response.StatusCode
            $response.Close()
            # The real unauthenticated review service must challenge the owner.
            return $false
        } catch [System.Net.WebException] {
            if ($_.Exception.Response) {
                $response = $_.Exception.Response
                $status = [int]$response.StatusCode
                $challenge = $response.Headers["WWW-Authenticate"]
                $response.Close()
                return ($status -eq 401 -and $challenge -like "*Penny Review*")
            }
            return $false
        }
    } catch { return $false }
}

try {
    New-Item -ItemType Directory -Force -Path $StateDir | Out-Null
    $ssh = (Get-Command ssh.exe -ErrorAction Stop).Source
    if (-not (Test-ReviewEndpoint)) {
        $arguments = @(
            "-N",
            "-L", ("127.0.0.1:{0}:127.0.0.1:{1}" -f $LocalPort, $RemotePort),
            "-o", "BatchMode=yes",
            "-o", "StrictHostKeyChecking=yes",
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
            if (Test-ReviewEndpoint) { $ready = $true; break }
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
    [System.Windows.MessageBox]::Show($_.Exception.Message, "Penny Review - Connection failed", "OK", "Error") | Out-Null
    exit 1
}
