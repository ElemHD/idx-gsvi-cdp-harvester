# Launches Chrome or Edge with remote debugging enabled on port 9222.
$ErrorActionPreference = "Stop"

Write-Host "===================================================================" -ForegroundColor Cyan
Write-Host "  Local Browser-Injected GSVI Harvester - Chrome CDP Launcher" -ForegroundColor Cyan
Write-Host "===================================================================" -ForegroundColor Cyan

$chromeCandidates = @(
    "C:\Program Files\Google\Chrome\Application\chrome.exe",
    "C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    "$env:LOCALAPPDATA\Google\Chrome\Application\chrome.exe",
    "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    "C:\Program Files\Microsoft\Edge\Application\msedge.exe"
)

$browserPath = $null
foreach ($path in $chromeCandidates) {
    if (Test-Path $path) {
        $browserPath = $path
        break
    }
}

if (-not $browserPath) {
    Write-Error "[!] Google Chrome atau Microsoft Edge tidak ditemukan di path standar."
    exit 1
}

$profileDir = "$env:USERPROFILE\.chrome_gsvi_debug_profile"
if (-not (Test-Path $profileDir)) {
    New-Item -ItemType Directory -Path $profileDir -Force | Out-Null
}

Write-Host "Menjalankan browser:" -ForegroundColor Yellow
Write-Host "  Path       : $browserPath"
Write-Host "  Debug Port : 9222"
Write-Host "  Profile    : $profileDir"
Write-Host "  Target URL : https://trends.google.com/trends/explore?geo=ID"
Write-Host ""

Start-Process -FilePath $browserPath -ArgumentList @(
    "--remote-debugging-port=9222",
    "--user-data-dir=$profileDir",
    "https://trends.google.com/trends/explore?geo=ID"
)

Write-Host "[OK] Browser berhasil diluncurkan!" -ForegroundColor Green
Write-Host "Tunggu tab Google Trends terbuka sempurna, lalu jalankan:"
Write-Host "  python gsvi_harvester.py" -ForegroundColor Cyan
