# Opens the running app in its own clean window: a separate browser profile with no extensions or old cache.
# Usage:  .\open-app.ps1                  (default http://localhost:8000)
param([string]$Url = "http://localhost:8000/")

$edge = @("${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe", "$env:ProgramFiles\Microsoft\Edge\Application\msedge.exe",
          "$env:ProgramFiles\Google\Chrome\Application\chrome.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1

if (-not $edge) {
    Start-Process $Url
    return
}
$profileDir = Join-Path $PSScriptRoot "data\app-window-profile"
Start-Process $edge -ArgumentList "--user-data-dir=`"$profileDir`"", "--no-first-run", "--no-default-browser-check", "--disable-extensions", "--app=$Url"
