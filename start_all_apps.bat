@echo off
REM ============================================================
REM VES Apps Auto-Start - Launches HRMS + Canteen on boot
REM ============================================================
REM This script starts both web apps in minimized windows.
REM It is called by the Windows Scheduled Task on logon.
REM ============================================================

REM --- Detect current IP address ---
set "CURRENT_IP=unknown"
for /f "tokens=2 delims=:" %%a in ('ipconfig ^| findstr /i "IPv4" ^| findstr "192.168"') do (
    set "CURRENT_IP=%%a"
)
for /f "tokens=* delims= " %%b in ("%CURRENT_IP%") do set "CURRENT_IP=%%b"

echo [%DATE% %TIME%] Starting VES Apps... >> "%~dp0autostart_log.txt"
echo [%DATE% %TIME%] Detected IP: %CURRENT_IP% >> "%~dp0autostart_log.txt"

REM Kill any existing Python processes on these ports to avoid conflicts
taskkill /f /fi "WINDOWTITLE eq VES HRMS" 2>nul
taskkill /f /fi "WINDOWTITLE eq Canteen App" 2>nul
timeout /t 2 /nobreak >nul

REM Start HRMS (port 5000) in a minimized window
REM Uses system Python (no venv needed)
start "VES HRMS" /min cmd /c "cd /d d:\HRApplicaiton\GLA_HR_Applications && python app.py >> hrms_log.txt 2>&1"

REM Wait 5 seconds before starting canteen to avoid port conflicts
timeout /t 5 /nobreak >nul

REM Start Canteen App (port 5001) in a minimized window
start "Canteen App" /min cmd /c "cd /d d:\CanteenApp && python app.py >> canteen_log.txt 2>&1"

echo [%DATE% %TIME%] Both apps launched. >> "%~dp0autostart_log.txt"

REM Show the URLs to the user
echo.
echo ============================================
echo  VES Apps Started Successfully!
echo ============================================
echo.
echo  HRMS URL:    http://%CURRENT_IP%:5000
echo  Canteen URL: http://%CURRENT_IP%:5001
echo.
echo  Share these links with other PCs on the network.
echo ============================================
