# Setup guide: KC Academy and Simulator

> **SYNTHETIC DEMONSTRATION DATA. NOT ACTUAL USSA POLICY OR UNDERWRITING RULES.** Never load real data into this prototype.

Install and run the Academy and the Simulator on Windows 10 or 11. No administrator rights, Docker, WSL or database server are needed.

## Quick start

1. Install **Python 3.12** and **Node.js 20 or later** (section 1).
2. Double-click **`setup.bat`** and wait for "Setup finished" (about 3 minutes the first time).
3. Double-click **`run.bat`**. The app opens at **http://localhost:8000**. Keep that window open.
4. To stop: double-click **`stop.bat`**.

## 1. Prerequisites

| Tool | Version | Check with | Get it from |
|---|---|---|---|
| Python | 3.12 | `py -3.12 --version` | https://www.python.org/downloads/ (tick "py launcher"; "Install just for me" needs no admin rights) |
| Node.js (includes npm) | 20 or later | `node --version` | https://nodejs.org/ |

You need an internet connection for the first run and about 1 GB of free disk space. If you copied the folder from another computer, delete `backend\.venv` and `frontend\node_modules` first; they are rebuilt automatically.

## 2. What `setup.bat`, `run.bat` and `stop.bat` do

* **`setup.bat`** creates the Python environment, installs the packages, creates `.env` from `.env.example` and builds the screens. Safe to run again.
* **`run.bat`** starts the app and opens it in its own clean browser window (Edge or Chrome, separate profile). Closing that window does not stop the app; `stop.bat` or Ctrl+C in the run window does.
* **`stop.bat`** stops this project's processes only.

PowerShell equivalents: `powershell -ExecutionPolicy Bypass -File .\start.ps1` (flags: `-Reset` deletes the local database, `-Test` runs the tests and the build, `-Dev` adds the hot-reload server on :5173, `-NoBrowser`).

## 3. Signing in

The sign-in screen offers one-click demo accounts: **Tara Trainee** (the learner), **Sasha Supervisor** (Team view, assignments, Academy analytics) and **Alex Admin**. For a shared machine set `DEMO_QUICK_LOGIN=false` in `.env`; all demo accounts then use `DEMO_PASSWORD`.

## 4. Where things live

| What | Where |
|---|---|
| The Knowledge Center articles (the only source of truth) | `knowledge_base\kc\*.kc.yaml` |
| Simulator cases, scoring and the emotional story cases | `configuration\simulator\vpp_nar.yaml` |
| Course, video, chapters, transcript, question bank | `knowledge_base\academy\` |
| Local database | `data\` |
| Logs | `logs\backend.log` |

Pass marks (80) are in the course file and in the simulator file. Change them there; no code is involved.

## 5. Check the installation

```powershell
powershell -ExecutionPolicy Bypass -File .\start.ps1 -Test
```

## 6. Troubleshooting

| Symptom | Fix |
|---|---|
| "running scripts is disabled on this system" | Use the `powershell -ExecutionPolicy Bypass -File` form; the `.bat` files already do |
| "Port 8000 is already in use" | Run `stop.bat` |
| Only a box saying "Loading…" | Your usual browser did not run the app. Run `open-app.ps1` for a clean window |
| `py` is not recognised | Reinstall Python 3.12 with the launcher selected |
| Startup says the database is from an earlier version | `start.ps1 -Reset` |
| Startup fails naming a YAML file, or says the answer key and the KC disagree | Fix the field or the KC step it names in `configuration\simulator\` or `knowledge_base\kc\` |
| The video will not play or skips | Use Edge or Chrome. The video is `knowledge_base\academy\media\vpp_nar_beginner_v2.mp4` |
| Sign-in keeps returning to the first screen | Use `http://localhost:8000` (not the computer's network name) and allow cookies |
| Anything else | Read `logs\backend.log` |
