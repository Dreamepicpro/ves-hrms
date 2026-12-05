# VES HRMS — Run it on a new PC (with the demo database)

Windows 10/11 only. All data created by the setup is **dummy demo data**.

## 1. Install two programs (once)

| Program | Download | Notes |
|---|---|---|
| **Python 3.11 – 3.13** | https://www.python.org/downloads/ | On the first installer screen tick **"Add python.exe to PATH"** |
| **SQL Server 2022 Express** | https://www.microsoft.com/sql-server/sql-server-downloads → *Express* → **Basic** | Keep the default instance name **SQLEXPRESS** |

Node.js is **not** needed — the built frontend (`frontend/build`) is already in the repo.

## 2. Get the code

```
git clone https://github.com/Dreamepicpro/ves-hrms.git
```
(or download the ZIP from GitHub and extract it)

## 3. One-time setup

Open the project folder → `demo_setup` → right-click **`setup_new_machine.bat`** → **Run as administrator**.

It will:
1. check Python and SQL Server Express,
2. create the Python environment (`venv`) and install packages,
3. create the `.env` settings file,
4. build the demo databases `gla_hr_master` and `etimetracklite1` (156 employees, 20 months of payroll,
   3 months of punches, leaves, bonus, appraisals, exits, meals …),
5. switch SQL Server to "SQL Server and Windows authentication" and restart it.

Takes about 5 minutes.

## 4. Start the app

Double-click **`demo_setup\start_demo.bat`** → the browser opens **http://localhost:5000** (wait ~15 s on first start).

| Role | Login | Password |
|---|---|---|
| HR | `hr_manager` | `hr123` |
| Admin | `admin` | `admin123` |
| MD | `md` | `md123` |
| Employee | *Employee* tab → Employee ID, e.g. `1010` | – |

If it says *"already logged in on another device"* click **Logout Other Device & Login**.

Canteen scanner app: http://localhost:5001

## Refresh demo data (before each demo)

Attendance and payroll are generated up to the day the database is built. Run
`demo_setup\start_demo.bat /refresh` (from a Command Prompt in the project folder) to rebuild the data for
today and start the app. This also wipes anything entered during an earlier demo.

## Troubleshooting

| Problem | Fix |
|---|---|
| `Python not found` | Reinstall Python with **Add python.exe to PATH** ticked, open a new window, run setup again |
| `SQL Server Express (instance SQLEXPRESS) not found` | Install SQL Server Express (Basic). A different instance name is not supported by the code (`.\SQLEXPRESS` in `engine/Db_connection.py`, `CanteenApp/app.py`) |
| `Login failed for user 'sa'` | Restart the service once: Services → *SQL Server (SQLEXPRESS)* → Restart (setup does this automatically) |
| Page does not load | Make sure the black "VES HRMS" window is still open; check `engine\logs\app.log` |
| Other PCs can't open `http://<this-pc-ip>:5000` | Allow port 5000 in Windows Firewall |

## What's where

- `app.py` — Flask backend (serves the React build on port 5000)
- `frontend/src` — React source; rebuild with `cd frontend` → `npm install` → `npm run build` (needs Node.js)
- `demo_setup/` — demo DB builder (`build_demo_db.py`), setup/start scripts, tests, `DEMO_README.md` (client changes)
- `migrations/_schema_*.json` — production table structures used to build the demo DB
