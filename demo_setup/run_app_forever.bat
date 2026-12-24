@echo off
REM Runs the HRMS app and restarts it if it stops.
cd /d "%~dp0.."
:loop
venv\Scripts\python.exe app.py
echo App stopped - restarting in 5 seconds...
timeout /t 5 /nobreak >nul
goto loop
