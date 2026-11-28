param(
    [Parameter(Mandatory = $true)]
    [ValidatePattern('^[A-Za-z0-9_-]{10,100}$')]
    [string]$DeviceId,
    [string]$GatewayUrl = 'https://devices.shopnoltd.dpdns.org',
    [switch]$BrowserHandoff
)

$ErrorActionPreference = 'Stop'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
if ($GatewayUrl -notmatch '^https://') { throw 'The Shopnoltd gateway must use HTTPS.' }

$identity = [Security.Principal.WindowsIdentity]::GetCurrent()
$principal = [Security.Principal.WindowsPrincipal]::new($identity)
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    throw 'Open PowerShell with Run as administrator, then run this installer again.'
}

$root = Join-Path $env:ProgramData 'Shopnoltd'
$pythonHome = Join-Path $root 'Python312'
$pythonArgs = ''
$pythonExe = Join-Path $pythonHome 'python.exe'
$pythonVersion = $null

# Prefer an existing real Python 3 installation; ignore the Microsoft Store
# execution-alias stub, which reports "Python was not found".
$pythonCommand = Get-Command python.exe -ErrorAction SilentlyContinue
if ($pythonCommand -and $pythonCommand.Source -notmatch '\\WindowsApps\\') {
    try {
        $candidateVersion = & $pythonCommand.Source --version 2>&1
        if ($LASTEXITCODE -eq 0 -and "$candidateVersion" -match '^Python 3\.') {
            $pythonExe = $pythonCommand.Source
            $pythonVersion = "$candidateVersion"
        }
    } catch { }
}
if (-not $pythonVersion) {
    $launcher = Get-Command py.exe -ErrorAction SilentlyContinue
    if ($launcher) {
        try {
            $candidateVersion = & $launcher.Source -3 --version 2>&1
            if ($LASTEXITCODE -eq 0 -and "$candidateVersion" -match '^Python 3\.') {
                $pythonExe = $launcher.Source
                $pythonVersion = "$candidateVersion"
                $pythonArgs = '-3'
            }
        } catch { }
    }
}

New-Item -ItemType Directory -Path $root -Force | Out-Null
if (-not $pythonVersion -and -not (Test-Path -LiteralPath $pythonExe -PathType Leaf)) {
    if (-not [Environment]::Is64BitOperatingSystem -or $env:PROCESSOR_ARCHITECTURE -eq 'ARM64') {
        throw 'Automatic Python bootstrap currently supports Windows x64 only. Install Python 3 x64 and retry.'
    }
    $pythonInstaller = Join-Path $env:TEMP 'shopnoltd-python-3.12.10-amd64.exe'
    $pythonInstallerUrl = 'https://www.python.org/ftp/python/3.12.10/python-3.12.10-amd64.exe'
    $pythonInstallerSha256 = '67b5635e80ea51072b87941312d00ec8927c4db9ba18938f7ad2d27b328b95fb'
    Write-Host 'Python 3 was not found. Downloading the isolated, verified Python 3.12 runtime...' -ForegroundColor Cyan
    try {
        Invoke-WebRequest -UseBasicParsing -Uri $pythonInstallerUrl -TimeoutSec 180 -OutFile $pythonInstaller
    } catch {
        Remove-Item -LiteralPath $pythonInstaller -Force -ErrorAction SilentlyContinue
        throw 'Could not download the verified Python runtime from python.org within 180 seconds.'
    }
    $downloadHash = (Get-FileHash -Path $pythonInstaller -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($downloadHash -ne $pythonInstallerSha256) {
        Remove-Item -LiteralPath $pythonInstaller -Force -ErrorAction SilentlyContinue
        throw 'Python installer failed its SHA-256 integrity check.'
    }
    $signature = Get-AuthenticodeSignature -FilePath $pythonInstaller
    if ($signature.Status -ne 'Valid' -or $signature.SignerCertificate.Subject -notmatch 'Python Software Foundation') {
        Remove-Item -LiteralPath $pythonInstaller -Force -ErrorAction SilentlyContinue
        throw 'Python installer Authenticode signature is not valid or is not from the Python Software Foundation.'
    }
    $installArgs = @('/quiet','InstallAllUsers=1','PrependPath=0','Include_launcher=0','Include_pip=0','Include_test=0','Include_doc=0',"TargetDir=$pythonHome")
    $install = Start-Process -FilePath $pythonInstaller -ArgumentList $installArgs -Wait -PassThru
    Remove-Item -LiteralPath $pythonInstaller -Force -ErrorAction SilentlyContinue
    if ($install.ExitCode -ne 0) { throw "Verified Python installation failed with exit code $($install.ExitCode)." }
    if (-not (Test-Path -LiteralPath $pythonExe -PathType Leaf)) { throw 'Verified Python installer completed but python.exe was not found in the isolated Shopnoltd runtime.' }
    $pythonVersion = & $pythonExe --version 2>&1
    if ($LASTEXITCODE -ne 0 -or "$pythonVersion" -ne 'Python 3.12.10') {
        throw 'The isolated Shopnoltd Python runtime did not pass its version check.'
    }
}
if (-not $pythonVersion -and (Test-Path -LiteralPath $pythonExe -PathType Leaf)) {
    $pythonVersion = & $pythonExe --version 2>&1
    if ($LASTEXITCODE -ne 0 -or "$pythonVersion" -notmatch '^Python 3\.') {
        throw 'The existing Shopnoltd Python runtime failed its version check.'
    }
}

$root = Join-Path $env:ProgramData 'Shopnoltd'
New-Item -ItemType Directory -Path $root -Force | Out-Null
& icacls.exe $root /inheritance:r /grant:r '*S-1-5-18:(OI)(CI)F' '*S-1-5-32-544:(OI)(CI)F' | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'Could not restrict the Shopnoltd agent directory permissions.' }

$agentPath = Join-Path $root 'agent.py'
$configPath = Join-Path $root 'executor.json'
$agentUrl = 'https://raw.githubusercontent.com/asaduzzamanbheramara-prog/shopnoltd/main/platform/remote-device/executor/agent.py'
$expectedAgentHash = 'd6716448b7fe65d33b1658a24c6ba1dd18a262a2e5f75d53e9db48cea01ba32d'
Invoke-WebRequest -UseBasicParsing -Uri $agentUrl -OutFile $agentPath
$actualAgentHash = (Get-FileHash -Path $agentPath -Algorithm SHA256).Hash.ToLowerInvariant()
if ($actualAgentHash -ne $expectedAgentHash) {
    Remove-Item -Path $agentPath -Force -ErrorAction SilentlyContinue
    throw 'Downloaded Shopnoltd agent failed its SHA-256 integrity check.'
}

$pairingBody = $null
if ($BrowserHandoff) {
    $listener = [System.Net.HttpListener]::new()
    $listener.Prefixes.Add('http://127.0.0.1:43821/')
    $challengeBytes = New-Object byte[] 32
    $rng = [Security.Cryptography.RandomNumberGenerator]::Create()
    $rng.GetBytes($challengeBytes)
    $challenge = [Convert]::ToBase64String($challengeBytes).TrimEnd('=').Replace('+','-').Replace('/','_')
    try {
        $listener.Start()
        Write-Host 'Waiting for the signed-in Shopnoltd website to complete the local pairing handoff...' -ForegroundColor Cyan
        Write-Host 'Keep this Administrator PowerShell window open. The listener is restricted to 127.0.0.1.' -ForegroundColor Yellow
        while ($true) {
            $context = $listener.GetContext()
            $request = $context.Request
            $response = $context.Response
            $origin = $request.Headers['Origin']
            if ($origin -ne 'https://devices.shopnoltd.dpdns.org') {
                $response.StatusCode = 403
                $response.Close()
                continue
            }
            $response.Headers.Add('Access-Control-Allow-Origin', $origin)
            $response.Headers.Add('Vary', 'Origin')
            $response.Headers.Add('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
            $response.Headers.Add('Access-Control-Allow-Headers', 'Content-Type')
            $response.Headers.Add('Access-Control-Allow-Private-Network', 'true')
            $response.Headers.Add('Cache-Control', 'no-store')
            if ($request.HttpMethod -eq 'OPTIONS') {
                $response.StatusCode = 204
                $response.Close()
                continue
            }
            if ($request.HttpMethod -eq 'GET' -and $request.Url.AbsolutePath -eq '/ready') {
                $payload = @{ challenge = $challenge } | ConvertTo-Json -Compress
                $bytes = [Text.Encoding]::UTF8.GetBytes($payload)
                $response.ContentType = 'application/json'
                $response.StatusCode = 200
                $response.OutputStream.Write($bytes, 0, $bytes.Length)
                $response.Close()
                continue
            }
            if ($request.HttpMethod -eq 'POST' -and $request.Url.AbsolutePath -eq '/pair') {
                if ($request.ContentLength64 -gt 4096) {
                    $response.StatusCode = 413
                    $response.Close()
                    throw 'Local pairing handoff payload is too large.'
                }
                $reader = [IO.StreamReader]::new($request.InputStream, $request.ContentEncoding)
                try { $handoff = $reader.ReadToEnd() | ConvertFrom-Json } finally { $reader.Dispose() }
                if ($handoff.challenge -cne $challenge -or $handoff.device_id -cne $DeviceId -or [string]::IsNullOrWhiteSpace($handoff.pairing_secret)) {
                    $response.StatusCode = 403
                    $response.Close()
                    throw 'Local pairing handoff challenge or device identity did not match.'
                }
                $pairingBody = @{
                    device_id = $DeviceId
                    pairing_secret = [string]$handoff.pairing_secret
                    hostname = $env:COMPUTERNAME
                    platform = 'windows'
                    agent_version = '2.1'
                } | ConvertTo-Json -Compress
                $response.ContentType = 'application/json'
                $ok = [Text.Encoding]::UTF8.GetBytes('{"ok":true}')
                $response.StatusCode = 200
                $response.OutputStream.Write($ok, 0, $ok.Length)
                $response.Close()
                break
            }
            $response.StatusCode = 404
            $response.Close()
        }
    }
    finally {
        if ($listener.IsListening) { $listener.Stop() }
        $listener.Close()
        [Array]::Clear($challengeBytes, 0, $challengeBytes.Length)
        $rng.Dispose()
    }
} else {
    $pairingSecret = Read-Host 'Paste the one-time Shopnoltd pairing code (input hidden)' -AsSecureString
    $ptr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($pairingSecret)
    try {
        $pairingCode = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr)
        if ([string]::IsNullOrWhiteSpace($pairingCode) -or $pairingCode.Length -lt 20) {
            throw 'The pairing code is missing or invalid.'
        }
        $pairingBody = @{
            device_id = $DeviceId
            pairing_secret = $pairingCode
            hostname = $env:COMPUTERNAME
            platform = 'windows'
            agent_version = '2.1'
        } | ConvertTo-Json -Compress
    }
    finally {
        [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr)
        $pairingCode = $null
        $pairingSecret.Dispose()
    }
}
$pairing = Invoke-RestMethod -Uri ($GatewayUrl.TrimEnd('/') + '/api/pairing/consume') -Method Post -ContentType 'application/json' -Body $pairingBody
$pairingBody = $null
if (-not $pairing.enrollment_token) { throw 'Pairing service did not return an enrollment grant.' }
$config = [ordered]@{
    gateway_url = $GatewayUrl.TrimEnd('/')
    device_id = $DeviceId
    enrollment_token = $pairing.enrollment_token
}
$json = $config | ConvertTo-Json -Depth 4
[IO.File]::WriteAllText($configPath, $json, [Text.UTF8Encoding]::new($false))

& icacls.exe $configPath /inheritance:r /grant:r '*S-1-5-18:F' '*S-1-5-32-544:F' | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'Could not restrict the Shopnoltd credential file permissions.' }

$account = $identity.Name
$taskArgs = if ($pythonArgs) { $pythonArgs + ' "' + $agentPath + '"' } else { '"' + $agentPath + '"' }
$action = New-ScheduledTaskAction -Execute $pythonExe -Argument $taskArgs
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $account
$taskPrincipal = New-ScheduledTaskPrincipal -UserId $account -LogonType Interactive -RunLevel Highest
Register-ScheduledTask -TaskName 'Shopnoltd Device Agent' -Action $action -Trigger $trigger -Principal $taskPrincipal -Description 'Outbound-only Shopnoltd device heartbeat and approved diagnostics.' -Force | Out-Null
Start-ScheduledTask -TaskName 'Shopnoltd Device Agent'

Write-Host 'Shopnoltd device agent installed and started.' -ForegroundColor Green
Write-Host 'The agent uses outbound HTTPS only and runs a fixed allowlist of diagnostics.'
Write-Host 'Refresh Shopnoltd My Devices after 30-90 seconds to confirm the heartbeat.'
Write-Host 'This agent does not enable remote screen control; desktop screen access needs the separately authorized MeshCentral agent.'
