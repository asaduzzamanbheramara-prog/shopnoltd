[CmdletBinding()]
param([switch]$OpenDeviceSetup)
$ErrorActionPreference = 'Stop'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$tag = 'shopnoltd-desktop-latest'
$api = "https://api.github.com/repos/asaduzzamanbheramara-prog/shopnoltd/releases/tags/$tag"
$dir = Join-Path $env:LOCALAPPDATA 'Shopnoltd\Installer'
New-Item -ItemType Directory -Path $dir -Force | Out-Null
$installer = Join-Path $dir 'Shopnoltd-Setup.exe'
$checksums = Join-Path $dir 'SHA256SUMS.txt'
try {
  $release = Invoke-RestMethod -Uri $api -Headers @{Accept='application/vnd.github+json';'User-Agent'='Shopnoltd-Setup'} -TimeoutSec 30
  if ($release.tag_name -ne $tag -or $release.draft) { throw 'Official desktop release is unavailable.' }
  $exe = @($release.assets | Where-Object name -CEQ 'Shopnoltd-Setup.exe') | Select-Object -First 1
  $sum = @($release.assets | Where-Object name -CEQ 'SHA256SUMS.txt') | Select-Object -First 1
  if (-not $exe -or -not $sum) { throw 'Release is missing installer or checksum manifest.' }
  Invoke-WebRequest -Uri $exe.browser_download_url -OutFile $installer -UseBasicParsing -TimeoutSec 180
  Invoke-WebRequest -Uri $sum.browser_download_url -OutFile $checksums -UseBasicParsing -TimeoutSec 30
  $line = Get-Content $checksums | Where-Object { $_ -match '^[a-fA-F0-9]{64}\s+\*?.*/?Shopnoltd-Setup\.exe
  if (-not $line) { throw 'Windows installer checksum entry is missing.' }
  $expected = ($line -split '\s+')[0].ToLowerInvariant()
  $actual = (Get-FileHash $installer -Algorithm SHA256).Hash.ToLowerInvariant()
  if ($actual -ne $expected) { throw 'SHA-256 mismatch; refusing to execute installer.' }
  Write-Host "Verified official installer ($actual)." -ForegroundColor Green
  $p = Start-Process -FilePath $installer -Wait -PassThru
  if ($p.ExitCode -ne 0) { throw "Installer exited with code $($p.ExitCode)." }
  Write-Host 'Shopnoltd desktop install/update completed.' -ForegroundColor Green
  if ($OpenDeviceSetup) { Start-Process 'https://shopnoltd.dpdns.org/devices' }
  else {
    $choice = Read-Host 'Open My Devices to connect this PC agent? (y/N)'
    if ($choice -match '^(y|yes)$') { Start-Process 'https://shopnoltd.dpdns.org/devices' }
  }
} catch {
  Write-Error ("Shopnoltd Setup failed safely: " + $_.Exception.Message)
  exit 1
} finally {
  Remove-Item $installer,$checksums -Force -ErrorAction SilentlyContinue
}
 } | Select-Object -First 1
  if (-not $line) { throw 'Windows installer checksum entry is missing.' }
  $expected = ($line -split '\s+')[0].ToLowerInvariant()
  $actual = (Get-FileHash $installer -Algorithm SHA256).Hash.ToLowerInvariant()
  if ($actual -ne $expected) { throw 'SHA-256 mismatch; refusing to execute installer.' }
  Write-Host "Verified official installer ($actual)." -ForegroundColor Green
  $p = Start-Process -FilePath $installer -Wait -PassThru
  if ($p.ExitCode -ne 0) { throw "Installer exited with code $($p.ExitCode)." }
  Write-Host 'Shopnoltd desktop install/update completed.' -ForegroundColor Green
  if ($OpenDeviceSetup) { Start-Process 'https://shopnoltd.dpdns.org/devices' }
  else {
    $choice = Read-Host 'Open My Devices to connect this PC agent? (y/N)'
    if ($choice -match '^(y|yes)$') { Start-Process 'https://shopnoltd.dpdns.org/devices' }
  }
} catch {
  Write-Error ("Shopnoltd Setup failed safely: " + $_.Exception.Message)
  exit 1
} finally {
  Remove-Item $installer,$checksums -Force -ErrorAction SilentlyContinue
}
