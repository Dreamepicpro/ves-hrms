@echo off
REM ============================================================
REM Fix Network Access - Allow Python through Windows Firewall
REM ============================================================
REM RIGHT-CLICK this file and select "Run as Administrator"
REM ============================================================

echo ============================================
echo  Fixing Firewall - Allow Python through
echo ============================================
echo.

REM --- Detect current IP address ---
set "CURRENT_IP=unknown"
for /f "tokens=2 delims=:" %%a in ('ipconfig ^| findstr /i "IPv4" ^| findstr "192.168"') do (
    set "CURRENT_IP=%%a"
)
for /f "tokens=* delims= " %%b in ("%CURRENT_IP%") do set "CURRENT_IP=%%b"

echo Detected IP: %CURRENT_IP%
echo.

REM Remove old port-only rules (they may conflict)
echo [1/6] Removing old port-only rules...
netsh advfirewall firewall delete rule name=VES_HRMS_WebApp 2>nul
netsh advfirewall firewall delete rule name=Canteen_WebApp 2>nul
echo.

REM Add Python venv as allowed program (HRMS)
echo [2/6] Allowing HRMS Python (venv) through firewall...
netsh advfirewall firewall add rule name="VES HRMS Python" dir=in action=allow program="d:\HRApplicaiton\GLA_HR_Applications\venv\Scripts\python.exe" enable=yes profile=any
echo.

REM Add system Python as allowed program (Canteen)
echo [3/6] Allowing Canteen Python through firewall...
netsh advfirewall firewall add rule name="Canteen Python" dir=in action=allow program="C:\Users\new\AppData\Local\Programs\Python\Python313\python.exe" enable=yes profile=any
echo.

REM Also add port rules as backup
echo [4/6] Adding port 5000 rule...
netsh advfirewall firewall add rule name="Port 5000 HRMS" dir=in action=allow protocol=TCP localport=5000 enable=yes profile=any
echo.

echo [5/6] Adding port 5001 rule...
netsh advfirewall firewall add rule name="Port 5001 Canteen" dir=in action=allow protocol=TCP localport=5001 enable=yes profile=any
echo.

REM Remove any existing Python BLOCK rules that Windows auto-created
echo [6/6] Removing any Python block rules...
netsh advfirewall firewall delete rule name="Python" dir=in action=block 2>nul
netsh advfirewall firewall delete rule name="python" dir=in action=block 2>nul
netsh advfirewall firewall delete rule name="Python 3.13" dir=in action=block 2>nul
echo.

echo ============================================
echo  Done! Try the links from another PC now:
echo  HRMS:    http://%CURRENT_IP%:5000
echo  Canteen: http://%CURRENT_IP%:5001
echo ============================================
pause
