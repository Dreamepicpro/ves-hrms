@echo off
REM ============================================================
REM  VES HRMS - starts automatically when Windows logs in.
REM  1. waits for SQL Server Express
REM  2. starts the HRMS app (restarts it if it ever stops)
REM  3. starts the public link; the link is written to Desktop\HRMS_LINK.txt
REM ============================================================
cd /d "%~dp0.."

REM wait up to ~2 minutes for SQL Server to be running
for /L %%i in (1,1,24) do (
    sc query "MSSQL$SQLEXPRESS" | find "RUNNING" >nul && goto :sql_ok
    net start "MSSQL$SQLEXPRESS" >nul 2>&1
    timeout /t 5 /nobreak >nul
)
:sql_ok

start "VES HRMS app" /min cmd /c demo_setup\run_app_forever.bat
start "VES HRMS public link" /min venv\Scripts\python.exe demo_setup\public_link.py
