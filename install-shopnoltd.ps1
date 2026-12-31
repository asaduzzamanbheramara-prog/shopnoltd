[CmdletBinding()]
param([switch]$OpenDeviceSetup)

$ErrorActionPreference = 'Stop'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$tag = 'shopnoltd-desktop-latest'
$api = "https://api.github.com/repos/asaduzzamanbheramara-prog/shopnoltd/releases/tags/$tag"
$dir = Join-Path ([IO.Path]::GetTempPath()) ('Shopnoltd-Installer-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $dir -Force | Out-Null
$installer = Join-Path $dir 'Shopnoltd-Setup.exe'
$checksums = Join-Path $dir 'SHA256SUMS.txt'

try {
    $release = Invoke-RestMethod -Uri $api -Headers @{ Accept = 'application/vnd.github+json'; 'User-Agent' = 'Shopnoltd-Setup' } -TimeoutSec 30
    if ($release.tag_name -ne $tag -or $release.draft) { throw 'Official desktop release is unavailable.' }
    if ($release.prerelease) {
        Write-Warning 'The current Shopnoltd desktop build is marked as a PRE-RELEASE.'
        if ($env:SHOPNOLTD_ALLOW_PRERELEASE -eq '1') {
            Write-Warning 'Pre-release installation explicitly allowed by SHOPNOLTD_ALLOW_PRERELEASE=1.'
        } else {
            $consent = Read-Host 'Continue installing this pre-release? (y/N)'
            if ($consent -notmatch '^(y|yes)

    $exe = @($release.assets | Where-Object { $_.name -ceq 'Shopnoltd-Setup.exe' } | Select-Object -First 1)
    $sum = @($release.assets | Where-Object { $_.name -ceq 'SHA256SUMS.txt' } | Select-Object -First 1)
    if ($exe.Count -eq 0 -or $sum.Count -eq 0) { throw 'Release is missing installer or checksum manifest.' }

    Invoke-WebRequest -Uri $exe[0].browser_download_url -OutFile $installer -UseBasicParsing -TimeoutSec 180
    Invoke-WebRequest -Uri $sum[0].browser_download_url -OutFile $checksums -UseBasicParsing -TimeoutSec 30

    $line = Get-Content -LiteralPath $checksums | Where-Object {
        $parts = $_ -split ' +', 2
        if ($parts.Count -eq 2) {
            $fileName = [IO.Path]::GetFileName($parts[1].TrimStart('*'))
            ($fileName -ceq 'Shopnoltd-Setup.exe') -and ($parts[0] -match '^[a-fA-F0-9]{64}$')
        } else { $false }
    } | Select-Object -First 1
    if (-not $line) { throw 'Windows installer checksum entry is missing.' }

    $expected = ($line -split ' +', 2)[0].ToLowerInvariant()
    $actual = (Get-FileHash -LiteralPath $installer -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($actual -ne $expected) { throw 'SHA-256 mismatch; refusing to execute installer.' }

    Write-Host "Verified official installer ($actual)." -ForegroundColor Green
    $process = Start-Process -FilePath $installer -Wait -PassThru
    if ($process.ExitCode -ne 0) { throw "Installer exited with code $($process.ExitCode)." }

    Write-Host 'Shopnoltd desktop install/update completed.' -ForegroundColor Green
    if ($OpenDeviceSetup) {
        Start-Process 'https://shopnoltd.dpdns.org/devices'
    } else {
        $choice = Read-Host 'Open My Devices to connect this PC agent? (y/N)'
        if ($choice -match '^(y|yes)$') { Start-Process 'https://shopnoltd.dpdns.org/devices' }
    }
} catch {
    Write-Error ("Shopnoltd Setup failed safely: " + $_.Exception.Message)
    exit 1
} finally {
    Remove-Item -LiteralPath $dir -Recurse -Force -ErrorAction SilentlyContinue
}
) { throw 'Cancelled; no changes made.' }
        }
    }

    $exe = @($release.assets | Where-Object { $_.name -ceq 'Shopnoltd-Setup.exe' } | Select-Object -First 1)
    $sum = @($release.assets | Where-Object { $_.name -ceq 'SHA256SUMS.txt' } | Select-Object -First 1)
    if ($exe.Count -eq 0 -or $sum.Count -eq 0) { throw 'Release is missing installer or checksum manifest.' }

    Invoke-WebRequest -Uri $exe[0].browser_download_url -OutFile $installer -UseBasicParsing -TimeoutSec 180
    Invoke-WebRequest -Uri $sum[0].browser_download_url -OutFile $checksums -UseBasicParsing -TimeoutSec 30

    $line = Get-Content -LiteralPath $checksums | Where-Object {
        $parts = $_ -split ' +', 2
        if ($parts.Count -eq 2) {
            $fileName = [IO.Path]::GetFileName($parts[1].TrimStart('*'))
            ($fileName -ceq 'Shopnoltd-Setup.exe') -and ($parts[0] -match '^[a-fA-F0-9]{64}$')
        } else { $false }
    } | Select-Object -First 1
    if (-not $line) { throw 'Windows installer checksum entry is missing.' }

    $expected = ($line -split ' +', 2)[0].ToLowerInvariant()
    $actual = (Get-FileHash -LiteralPath $installer -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($actual -ne $expected) { throw 'SHA-256 mismatch; refusing to execute installer.' }

    Write-Host "Verified official installer ($actual)." -ForegroundColor Green
    $process = Start-Process -FilePath $installer -Wait -PassThru
    if ($process.ExitCode -ne 0) { throw "Installer exited with code $($process.ExitCode)." }

    Write-Host 'Shopnoltd desktop install/update completed.' -ForegroundColor Green
    if ($OpenDeviceSetup) {
        Start-Process 'https://shopnoltd.dpdns.org/devices'
    } else {
        $choice = Read-Host 'Open My Devices to connect this PC agent? (y/N)'
        if ($choice -match '^(y|yes)$') { Start-Process 'https://shopnoltd.dpdns.org/devices' }
    }
} catch {
    Write-Error ("Shopnoltd Setup failed safely: " + $_.Exception.Message)
    exit 1
} finally {
    Remove-Item -LiteralPath $installer,$checksums -Force -ErrorAction SilentlyContinue
}
