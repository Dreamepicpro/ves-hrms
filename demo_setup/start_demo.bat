@echo off
REM ============================================================
REM  VES HRMS - DEMO launcher (this PC)
REM  HRMS     : http://localhost:5000
REM  Canteen  : http://localhost:5001
REM  Pass /refresh to rebuild the demo database first (dates move to today).
REM ============================================================
cd /d "%~dp0.."

if /I "%1"=="/refresh" (
    echo Rebuilding demo database...
    venv\Scripts\python.exe demo_setup\build_demo_db.py
)

start "VES HRMS" cmd /k "venv\Scripts\python.exe app.py"
start "Canteen App" /min cmd /k "cd CanteenApp && ..\venv\Scripts\python.exe app.py"
timeout /t 15 /nobreak >nul
start "" http://localhost:5000
