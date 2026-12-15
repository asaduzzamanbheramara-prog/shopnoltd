[CmdletBinding()]
param(
    [ValidateSet("Chrome", "Edge")]
    [string]$Browser = "Chrome"
)

$ErrorActionPreference = "Stop"
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$extensionPath = Join-Path $repoRoot "browser-extension"
$profileRoot = Join-Path $env:LOCALAPPDATA ("Shopnoltd\BrowserProfiles\{0}\Shopnoltd-Agent" -f $Browser)

if (-not (Test-Path (Join-Path $extensionPath "manifest.json"))) {
    throw "Shopno Agent extension source not found: $extensionPath"
}

$programFilesX86 = [Environment]::GetEnvironmentVariable('ProgramFiles(x86)')
$exeCandidates = if ($Browser -eq "Chrome") {
    @(
        "$env:ProgramFiles\Google\Chrome\Application\chrome.exe",
        ($programFilesX86 + "\Google\Chrome\Application\chrome.exe"),
        "$env:LOCALAPPDATA\Google\Chrome\Application\chrome.exe"
    )
} else {
    @(
        ($programFilesX86 + "\Microsoft\Edge\Application\msedge.exe"),
        "$env:ProgramFiles\Microsoft\Edge\Application\msedge.exe",
        "$env:LOCALAPPDATA\Microsoft\Edge\Application\msedge.exe"
    )
}

$browserExe = $exeCandidates | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1
if (-not $browserExe) { throw "$Browser executable was not found." }

$processName = if ($Browser -eq "Chrome") { "chrome.exe" } else { "msedge.exe" }
$profileArg = '--user-data-dir="' + $profileRoot + '"'
$alreadyRunning = Get-CimInstance Win32_Process -Filter "Name='$processName'" |
    Where-Object { $_.CommandLine -and $_.CommandLine.Contains($profileRoot) } |
    Select-Object -First 1
if ($alreadyRunning) {
    Write-Host "$Browser Shopnoltd profile is already running. Reuse that window; no second process was started."
    Write-Host "If the extension was not loaded, close only the Shopnoltd Agent browser window and run this script again."
    exit 0
}

New-Item -ItemType Directory -Force -Path $profileRoot | Out-Null
$arguments = @(
    $profileArg,
    ('--load-extension="' + $extensionPath + '"'),
    ('--disable-extensions-except="' + $extensionPath + '"'),
    "--no-first-run",
    "--no-default-browser-check",
    "--disable-sync",
    "https://shopnoltd.dpdns.org/ai"
)
Start-Process -FilePath $browserExe -ArgumentList $arguments
Write-Host "Started $Browser with the isolated Shopnoltd Agent profile."
Write-Host "Profile: $profileRoot"
Write-Host "Extension: $extensionPath"
Write-Host "Sign in to Shopnoltd. The portal will connect the extension automatically."
Write-Host "For another website, open its tab and use the extension popup -> Allow this website."
