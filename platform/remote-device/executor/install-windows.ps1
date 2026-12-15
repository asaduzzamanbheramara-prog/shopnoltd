param(
    [Parameter(Mandatory = $true)]
    [ValidatePattern('^[A-Za-z0-9_-]{10,100}$')]
    [string]$DeviceId,
    [string]$GatewayUrl = 'https://devices.shopnoltd.dpdns.org',
    [string]$PairingSecret = ''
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
$pythonHome = Join-Path $root 'Python315'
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
    $pythonArchive = Join-Path $env:TEMP 'shopnoltd-python-3.15.2-embed-amd64.zip'
    $pythonArchiveUrl = 'https://www.python.org/ftp/python/3.15.2/python-3.15.2-embed-amd64.zip'
    $pythonArchiveSha256 = 'd012f3aa29cf07436dae8aea1fec0fd195c2612a0b059b1f915ae0afb9ad1f62'
    Write-Host 'Python 3 was not found. Downloading the verified, portable Python 3.15 runtime...' -ForegroundColor Cyan
    try {
        Invoke-WebRequest -UseBasicParsing -Uri $pythonArchiveUrl -TimeoutSec 180 -OutFile $pythonArchive
    } catch {
        Remove-Item -LiteralPath $pythonArchive -Force -ErrorAction SilentlyContinue
        throw 'Could not download the verified Python runtime from python.org within 180 seconds.'
    }
    $downloadHash = (Get-FileHash -Path $pythonArchive -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($downloadHash -ne $pythonArchiveSha256) {
        Remove-Item -LiteralPath $pythonArchive -Force -ErrorAction SilentlyContinue
        throw 'Python runtime archive failed its SHA-256 integrity check.'
    }
    try {
        Expand-Archive -LiteralPath $pythonArchive -DestinationPath $pythonHome -Force
    } finally {
        Remove-Item -LiteralPath $pythonArchive -Force -ErrorAction SilentlyContinue
    }
    if (-not (Test-Path -LiteralPath $pythonExe -PathType Leaf)) {
        throw 'Verified Python archive was extracted but python.exe was not found.'
    }
    $signature = Get-AuthenticodeSignature -FilePath $pythonExe
    if ($signature.Status -ne 'Valid' -or $signature.SignerCertificate.Subject -notmatch 'Python Software Foundation') {
        throw 'Embedded Python executable Authenticode signature is not valid or is not from the Python Software Foundation.'
    }
    $pythonVersion = & $pythonExe --version 2>&1
    if ($LASTEXITCODE -ne 0 -or "$pythonVersion" -ne 'Python 3.15.2') {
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
$expectedAgentHash = 'df09189b0de2f404704f0a839521a0406c4317154509f6866aa6411a6287327e'
Invoke-WebRequest -UseBasicParsing -Uri $agentUrl -OutFile $agentPath
$actualAgentHash = (Get-FileHash -Path $agentPath -Algorithm SHA256).Hash.ToLowerInvariant()
if ($actualAgentHash -ne $expectedAgentHash) {
    Remove-Item -Path $agentPath -Force -ErrorAction SilentlyContinue
    throw 'Downloaded Shopnoltd agent failed its SHA-256 integrity check.'
}

$pairingBody = $null
if ([string]::IsNullOrWhiteSpace($PairingSecret)) {
    $securePairingSecret = Read-Host 'Paste the one-time Shopnoltd pairing code (input hidden)' -AsSecureString
    $ptr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($securePairingSecret)
    try {
        $pairingCode = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr)
    }
    finally {
        [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr)
        $securePairingSecret.Dispose()
    }
} else {
    $pairingCode = $PairingSecret
}
if ([string]::IsNullOrWhiteSpace($pairingCode) -or $pairingCode.Length -lt 20 -or $pairingCode.Length -gt 128) {
    $pairingCode = $null
    throw 'The one-time pairing credential is missing or invalid.'
}
$pairingBody = @{
    device_id = $DeviceId
    pairing_secret = $pairingCode
    hostname = $env:COMPUTERNAME
    platform = 'windows'
    agent_version = '2.1'
} | ConvertTo-Json -Compress
$pairingCode = $null
$PairingSecret = $null
$pairing = Invoke-RestMethod -Uri ($GatewayUrl.TrimEnd('/') + '/api/pairing/consume') -Method Post -ContentType 'application/json' -UserAgent 'Shopnoltd-Device-Installer/2.1' -Body $pairingBody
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
