# Setup guide

> **SYNTHETIC DEMONSTRATION DATA — NOT ACTUAL USSA POLICY OR UNDERWRITING RULES.** Never load real data into this prototype.

How to install and run the KC Trainer and Assistant on a Windows 10 or 11 computer. No administrator rights, Docker, WSL or database server are needed to run it.

## Quick start

1. Install **Python 3.12** and **Node.js 20 or later** (section 1).
2. Double-click **`setup.bat`** and wait for "Setup finished" (about 5 minutes the first time).
3. Optional: open `.env` in Notepad and put a Gemini key after `GEMINI_API_KEY_1=` (section 6).
4. Double-click **`run.bat`**. The app opens at **http://localhost:8000**. Keep that window open.
5. To stop: double-click **`stop.bat`**.

The rest of this page explains the same steps with PowerShell.

### With PowerShell

If Python 3.12 and Node.js 20 or later are already installed, open PowerShell in the project folder and run:

```powershell
powershell -ExecutionPolicy Bypass -File .\start.ps1
```

The first run installs everything (about 4 to 10 minutes). The app then opens in its own window at **http://localhost:8000**. Choose a demo account on the sign-in screen.

That window uses a separate, clean browser profile (no extensions, no old cache). To open it again while the app is running: `powershell -ExecutionPolicy Bypass -File .\open-app.ps1`.

## 1. Install the prerequisites

| Tool | Version | Check with | Get it from |
|---|---|---|---|
| Python | 3.12 | `py -3.12 --version` | https://www.python.org/downloads/ — tick "py launcher"; "Install just for me" needs no admin rights |
| Node.js (includes npm) | 20 or later | `node --version` | https://nodejs.org/ |
| English (US) OCR | built into Windows | see section 7 | Settings → Time & language → Language & region |

You also need an internet connection for the first run and about 2 GB of free disk space.

**Memory.** The app itself uses about 100 MB and the browser a few hundred. On an 8 GB machine or smaller, close other heavy applications before a presentation.

## 2. Get the project

Put the project folder anywhere your account can write to. Folder names with spaces are fine. Then open PowerShell **in that folder** (in File Explorer: right-click the folder → "Open in Terminal").

If you copied the folder from another computer, delete `backend\.venv` and `frontend\node_modules` first. They are rebuilt automatically and do not work across machines.

## 3. First run

```powershell
powershell -ExecutionPolicy Bypass -File .\start.ps1
```

Windows blocks scripts by default. `-ExecutionPolicy Bypass` allows this one run only and does not change your system setting.

The script:
1. creates a Python virtual environment in `backend\.venv`;
2. installs Python and frontend packages;
3. creates `.env` from `.env.example` if you do not have one;
4. downloads a small local search-by-meaning model (about 70 MB, once);
5. builds the user interface;
6. creates and fills the demo database;
7. starts the app and opens the browser.

Leave the window open while you use the app.

## 4. Sign in

The sign-in screen shows one-click demo accounts.

| Account | Username | Can do |
|---|---|---|
| Tara Trainee | `trainee.demo` | Practise in the simulator (own attempts), ask the assistant |
| Priya Processor | `processor.demo` | Ask the assistant, read the Knowledge Center |
| Uma Underwriter | `underwriter.demo` | Same, plus the audit log |
| Sam Senior Underwriter | `senior.demo` | Same, plus the audit log |
| Sasha Supervisor | `supervisor.demo` | Also sees everyone's simulator attempts and resets the demo data |
| Alex Admin | `admin.demo` | Same as the supervisor |

Password sign-in also works. The default password is `Synthetic-Demo-2026`; change `DEMO_PASSWORD` in `.env`, then reset the demo data. Set `DEMO_QUICK_LOGIN=false` to remove the one-click buttons on a shared computer.

## 5. Stop, restart, reset

| To | Do this |
|---|---|
| Stop | Press Ctrl+C in the window, or run `powershell -ExecutionPolicy Bypass -File .\stop.ps1` |
| Start again | Run `start.ps1` again (takes under a minute) |
| Reset the demo data in the app | Sign in as the supervisor → **Reset demo data** (the audit trail is archived to `data\audit_archive`) |
| Rebuild the database from scratch | `start.ps1 -Reset` |

## 6. Optional: connect Gemini

Without a key the app runs in **offline mode**: the simulator, search and KC answers all work, and nothing is sent anywhere.

To use Gemini:
1. Create a free API key at https://aistudio.google.com/apikey in a Google project that has **billing disabled**.
2. Open `.env` in a text editor and set `GEMINI_API_KEY_1=` to the key.
3. Restart the app.
4. Open the assistant: the top-right label says **Gemini** (not Offline mode).
5. Run the live check (it lists models and sends one tiny made-up request):
```powershell
.\backend\.venv\Scripts\python.exe scripts\check_gemini.py
```

**Model and pacing.** The default model is `gemini-3.5-flash-lite`, with `gemini-3.1-flash-lite` tried when it is overloaded. Requests are queued and sent at least 4.5 seconds apart, at most 15 a minute and 400 a day; the daily count resets at midnight Pacific time. One question uses at most two requests. A request that would wait more than 20 seconds gets the local answer instead. Google sets the real limits per project and does not publish them, so check yours at https://aistudio.google.com/rate-limit and adjust the `GEMINI_*` lines in `.env`.

Quota applies per Google project, not per key. Never paste a key into chat, email or source control. Free-tier input may be used by Google to improve its products, so send synthetic data only.

Before relying on it in front of anyone, run the live check and ask the assistant a question.

## 7. Optional features

**Reading pictures (OCR).** Pictures attached to a chat are read with the Windows OCR engine. If it is unavailable, add English (United States) under Language & region and include its optional "Optical character recognition" feature.

**Search by meaning.** Lets casual wording find the right KC step. It runs on this computer, needs about 200 MB of memory and is downloaded on the first start. To fetch it by hand:
```powershell
.\backend\.venv\Scripts\python.exe scripts\download_models.py
```
In `.env`, `VECTOR_SEARCH=auto` loads it only when at least 350 MB is free, `on` forces it, `off` disables it. Restart and reset the demo data after changing it.

**PostgreSQL instead of SQLite.**
```powershell
.\backend\.venv\Scripts\python.exe -m pip install "psycopg[binary]==3.3.9"
```
Set `DATABASE_URL=postgresql+psycopg://user:password@host:5432/dbname` in `.env` and start the app. Tables are created by migrations. Use an empty database of its own: **Reset demo data** drops the application's tables.

**Upload malware scanning.** Uses Microsoft Defender when present. `MALWARE_SCAN=required` refuses uploads that cannot be scanned; `off` disables it.

## 8. Check the installation

```powershell
powershell -ExecutionPolicy Bypass -File .\start.ps1 -Test
```
This runs the automated tests and builds the interface.

To also run the tests against a real, temporary PostgreSQL:
```powershell
cd backend
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
$env:TEST_POSTGRES = "1"; .\.venv\Scripts\python.exe -m pytest; $env:TEST_POSTGRES = $null
```

## 9. For developers

```powershell
powershell -ExecutionPolicy Bypass -File .\start.ps1 -Dev
```
Adds a hot-reloading interface at http://localhost:5173. API documentation is at http://127.0.0.1:8000/docs.

| Flag | Effect |
|---|---|
| `-Reset` | Delete the local SQLite database before starting |
| `-Test` | Run tests and build, then exit |
| `-Dev` | Also run the Vite development server |
| `-NoBrowser` | Do not open the browser |
| `-SkipModels` | Do not download the search model |

After changing a database model, add a migration in `backend\migrations\versions`; a test fails if they drift apart.

## 10. Troubleshooting

| Symptom | Fix |
|---|---|
| "running scripts is disabled on this system" | Use the `powershell -ExecutionPolicy Bypass -File` form |
| "Port 8000 is already in use" | Run `stop.ps1` |
| Only a box saying "Loading the KC Trainer and Assistant…" | Your usual browser did not run the app (often an extension or low memory). Run `open-app.ps1` for a clean window |
| `py` is not recognised | Reinstall Python 3.12 with the launcher selected |
| "out of memory", or the browser shows `ERR_INSUFFICIENT_RESOURCES` | Close editors, browsers and chat apps; set `VECTOR_SEARCH=off` |
| Startup says the database is from an earlier version | `start.ps1 -Reset` (a database from the SOP version is upgraded automatically, so this should be rare) |
| Startup fails naming a YAML file, or says the answer key and the KC disagree | Fix the field or KC step it names in `configuration\simulator\` or `knowledge_base\kc\` |
| Sign-in keeps returning to the first screen | Use `http://localhost:8000` (not the computer's network name) and allow cookies |
| "Too many sign-in attempts" or "Too many AI requests" | Wait one minute |
| Account locked | Wait five minutes, or reset with `start.ps1 -Reset` |
| The live check shows old settings, or warns that the terminal overrides `.env` | VS Code can copy `.env` into a terminal when it opens. Close the terminal and open a new one |
| Gemini "model is not available" | Set `GEMINI_MODEL` to a model your free tier lists (the live check shows them) |
| "daily quota used up" or "per-minute limit reached" | Wait for the reset, or lower the limits in `.env` to match your AI Studio page |
| Anything else | Read `logs\backend.log` |
