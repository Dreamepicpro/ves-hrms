@echo off
REM One-time: makes SQL Server Express start with Windows (needs admin - click Yes).
net session >nul 2>&1
if errorlevel 1 (
    powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
    exit /b
)
sc config "MSSQL$SQLEXPRESS" start= auto
net start "MSSQL$SQLEXPRESS" >nul 2>&1
echo.
echo SQL Server Express will now start automatically with Windows.
timeout /t 5
