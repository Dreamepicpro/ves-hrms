@echo off
REM Runs VES HRMS on port 5000 and restarts it if it stops.
title VES HRMS - keep this window open
cd /d "%~dp0"
:loop
venv\Scripts\python.exe app.py
echo App stopped - restarting in 10 seconds...
timeout /t 10 /nobreak >nul
goto loop
