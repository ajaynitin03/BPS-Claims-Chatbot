# Stops this project's backend and frontend processes (only processes started from this folder or running this app).
$root = $PSScriptRoot
$stopped = 0
Get-CimInstance Win32_Process -Filter "Name='python.exe' OR Name='node.exe'" | Where-Object {
    $line = [string]$_.CommandLine
    ($line -match "uvicorn app\.main:app") -or ($line.Contains($root) -and $line -match "vite")
} | ForEach-Object {
    Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue
    $stopped++
}
Write-Host "Stopped $stopped process(es)."
