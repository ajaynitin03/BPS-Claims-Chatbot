# Starts the KC Trainer and Assistant (synthetic demo) on Windows. No admin rights, Docker or WSL needed.
# Usage:  .\start.ps1               install if needed, run backend + frontend, open the browser
#         .\start.ps1 -Setup        install and build only, do not start (used by setup.bat)
#         .\start.ps1 -Reset        delete the local demo database first (it is re-seeded)
#         .\start.ps1 -Test         run backend tests and the frontend type-check/build, then exit
#         .\start.ps1 -Dev          also run the hot-reload dev server on :5173 (for editing the UI)
#         .\start.ps1 -NoBrowser    do not open the browser
#         .\start.ps1 -SkipModels   do not download the optional local search model
param([switch]$Test, [switch]$Reset, [switch]$NoBrowser, [switch]$SkipModels, [switch]$Dev, [switch]$Setup)

$ErrorActionPreference = "Stop"
$root = $PSScriptRoot
$backend = Join-Path $root "backend"
$frontend = Join-Path $root "frontend"
$data = Join-Path $root "data"
$python = Join-Path $backend ".venv\Scripts\python.exe"

function Assert-Ok($what) { if ($LASTEXITCODE -ne 0) { throw "$what failed (exit code $LASTEXITCODE)." } }

if (-not (Get-Command node -ErrorAction SilentlyContinue)) { throw "Node.js is not installed. See SETUP.md, step 1." }
if (-not (Test-Path $python)) {
    if (-not (Get-Command py -ErrorAction SilentlyContinue)) { throw "The Python launcher 'py' was not found. Install Python 3.12 (SETUP.md, step 1)." }
    Write-Host "Creating Python virtual environment..."
    py -3.12 -m venv (Join-Path $backend ".venv"); Assert-Ok "venv creation (is Python 3.12 installed?)"
    & $python -m pip install --upgrade pip --quiet
}
$marker = Join-Path $backend ".venv\requirements.installed"
$requirements = Join-Path $backend "requirements.txt"
if (-not (Test-Path $marker) -or (Get-Item $requirements).LastWriteTime -gt (Get-Item $marker).LastWriteTime) {
    Write-Host "Installing Python dependencies (the first run takes a few minutes)..."
    & $python -m pip install -r $requirements --quiet; Assert-Ok "pip install"
    Set-Content -Path $marker -Value (Get-Date -Format o) -Encoding ascii
}
$npmMarker = Join-Path $frontend "node_modules\.package-lock.json"
if (-not (Test-Path $npmMarker) -or (Get-Item (Join-Path $frontend "package.json")).LastWriteTime -gt (Get-Item $npmMarker).LastWriteTime) {
    Write-Host "Installing frontend dependencies..."
    Push-Location $frontend; try { npm install --no-fund --no-audit; Assert-Ok "npm install" } finally { Pop-Location }
}
if (-not (Test-Path (Join-Path $root ".env"))) {
    Copy-Item (Join-Path $root ".env.example") (Join-Path $root ".env")
    Write-Host "Created .env from .env.example (no API keys: local mode)."
}

if ($Test) {
    Push-Location $backend; try { & $python -m pytest; Assert-Ok "backend tests" } finally { Pop-Location }
    Push-Location $frontend; try { npm run build; Assert-Ok "frontend build" } finally { Pop-Location }
    return
}

$ports = if ($Dev) { 8000, 5173 } else { , 8000 }
foreach ($port in $ports) {
    if (-not $Setup -and (Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue)) {
        throw "Port $port is already in use. Run .\stop.ps1 and try again."
    }
}

if ($Reset) {
    Get-ChildItem $data -Filter "ussa_copilot.sqlite*" -ErrorAction SilentlyContinue | Remove-Item -Force
    Write-Host "Local demo database removed; it will be re-seeded."
}

$totalGb = (Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory / 1GB
if (-not $SkipModels -and $totalGb -ge 3.5 -and -not (Test-Path (Join-Path $data "models"))) {
    Write-Host "Downloading the local search-by-meaning model (about 70 MB, one time). Use -SkipModels to skip."
    try { & $python (Join-Path $root "scripts\download_models.py"); Assert-Ok "model download" }
    catch { Write-Warning "Model download failed. The app will use keyword search only." }
}

# Build the user interface once (and again only when its sources change).
$index = Join-Path $frontend "dist\index.html"
$sources = Get-ChildItem (Join-Path $frontend "src"), (Join-Path $frontend "index.html") -Recurse -File
if (-not (Test-Path $index) -or ($sources | Where-Object { $_.LastWriteTime -gt (Get-Item $index).LastWriteTime })) {
    Write-Host "Building the user interface..."
    Push-Location $frontend; try { npm run build; Assert-Ok "frontend build (close other heavy apps if it ran out of memory)" } finally { Pop-Location }
}
if ($Setup) { Write-Host "Everything is installed and built."; return }
$url = if ($Dev) { "http://localhost:5173" } else { "http://localhost:8000" }

Write-Host "Starting the app..."
$api = Start-Process -FilePath $python -ArgumentList "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000" `
    -WorkingDirectory $backend -NoNewWindow -PassThru
$opener = $null
try {
    $ready = $false
    foreach ($i in 1..300) {
        if ($api.HasExited) { throw "Backend exited during startup. Read the messages above and logs\backend.log. If the database is from an older version, run .\start.ps1 -Reset" }
        try { Invoke-RestMethod "http://127.0.0.1:8000/api/health" -TimeoutSec 2 | Out-Null; $ready = $true; break }
        catch { Start-Sleep -Seconds 1 }
    }
    if (-not $ready) { throw "Backend did not become healthy within five minutes." }
    Write-Host ""
    Write-Host "  Open $url   (Ctrl+C stops the app; or run .\stop.ps1)"
    Write-Host ""
    if (-not $NoBrowser) {
        $opener = Start-Job -ArgumentList $url, (Join-Path $root "open-app.ps1") { param($u, $open) foreach ($i in 1..60) { try { Invoke-WebRequest $u -UseBasicParsing -TimeoutSec 2 | Out-Null; powershell -NoProfile -ExecutionPolicy Bypass -File $open -Url $u; break } catch { Start-Sleep -Seconds 1 } } }
    }
    if ($Dev) {
        Push-Location $frontend
        try { npm run dev } finally { Pop-Location }
    } else {
        Wait-Process -Id $api.Id
    }
}
finally {
    if ($opener) { Remove-Job $opener -Force -ErrorAction SilentlyContinue }
    if ($api -and -not $api.HasExited) {
        taskkill /PID $api.Id /T /F | Out-Null  # venv launchers spawn a child interpreter: stop the tree
        Write-Host "Backend stopped."
    }
}
