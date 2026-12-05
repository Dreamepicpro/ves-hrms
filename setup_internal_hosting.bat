@echo off
REM ============================================================
REM VES Internal Hosting - One-Time Admin Setup
REM ============================================================
REM RIGHT-CLICK this file and select "Run as Administrator"
REM This sets up firewall rules and auto-start scheduled tasks.
REM ============================================================

echo ============================================
echo  VES Internal Hosting - Admin Setup
echo ============================================
echo.

REM --- Detect current IP address ---
for /f "tokens=2 delims=:" %%a in ('ipconfig ^| findstr /i "IPv4" ^| findstr "192.168"') do (
    set "CURRENT_IP=%%a"
)
REM Trim leading space
for /f "tokens=* delims= " %%b in ("%CURRENT_IP%") do set "CURRENT_IP=%%b"

if "%CURRENT_IP%"=="" (
    echo [WARNING] Could not auto-detect IP. Using 0.0.0.0
    set "CURRENT_IP=0.0.0.0"
)

echo Detected IP: %CURRENT_IP%
echo.

REM --- Firewall Rules ---
echo [1/4] Adding firewall rule for HRMS (port 5000)...
netsh advfirewall firewall add rule name=VES_HRMS_WebApp dir=in action=allow protocol=TCP localport=5000
echo.

echo [2/4] Adding firewall rule for Canteen (port 5001)...
netsh advfirewall firewall add rule name=Canteen_WebApp dir=in action=allow protocol=TCP localport=5001
echo.

REM --- Scheduled Tasks (auto-start on logon) ---
echo [3/4] Creating auto-start task for all VES apps...
schtasks /create /tn "VES_Apps_AutoStart" /tr "d:\HRApplicaiton\GLA_HR_Applications\start_all_apps.bat" /sc onlogon /rl highest /f
echo.

echo [4/4] Setting network profile to Private (required for sharing)...
powershell -Command "Get-NetConnectionProfile | Where-Object {$_.InterfaceAlias -like '*Ethernet*' -or $_.InterfaceAlias -like '*Wi-Fi*'} | Set-NetConnectionProfile -NetworkCategory Private" 2>nul
echo.

echo ============================================
echo  Setup Complete!
echo ============================================
echo.
echo  HRMS URL:    http://%CURRENT_IP%:5000
echo  Canteen URL: http://%CURRENT_IP%:5001
echo.
echo  NOTE: If the IP changes, the apps will still work.
echo  Just use the new IP shown when start_all_apps.bat runs.
echo  Both apps will auto-start when any user logs in.
echo ============================================
pause
