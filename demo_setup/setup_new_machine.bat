@echo off
REM ============================================================
REM  VES HRMS - one-time setup on a new Windows PC
REM  Prerequisites (install first):
REM    1. Python 3.11+  (tick "Add python.exe to PATH")
REM    2. SQL Server 2022 Express (Basic install, instance SQLEXPRESS)
REM  Then right-click this file -> "Run as administrator".
REM ============================================================
setlocal
cd /d "%~dp0.."
echo.
echo === VES HRMS setup ===
echo Project folder: %CD%
echo.

net session >nul 2>&1
if errorlevel 1 (
    echo [!] Please right-click setup_new_machine.bat and choose "Run as administrator".
    pause
    exit /b 1
)

REM ---- 1. Python ----
set "PY="
where py >nul 2>&1 && set "PY=py -3"
if not defined PY ( where python >nul 2>&1 && set "PY=python" )
if not defined PY (
    echo [!] Python not found. Install Python 3.11+ from https://www.python.org/downloads/
    echo     and tick "Add python.exe to PATH", then run this again.
    pause
    exit /b 1
)
echo [1/5] Python found:
%PY% --version

REM ---- 2. SQL Server Express ----
sc query "MSSQL$SQLEXPRESS" >nul 2>&1
if errorlevel 1 (
    echo [!] SQL Server Express ^(instance SQLEXPRESS^) not found.
    echo     Install SQL Server 2022 Express ^(Basic^) from
    echo     https://www.microsoft.com/sql-server/sql-server-downloads  then run this again.
    pause
    exit /b 1
)
net start "MSSQL$SQLEXPRESS" >nul 2>&1
echo [2/5] SQL Server Express found and running

REM ---- 3. Python packages ----
if not exist venv\Scripts\python.exe (
    echo [3/5] Creating Python environment...
    %PY% -m venv venv || goto :fail
) else (
    echo [3/5] Python environment exists
)
venv\Scripts\python.exe -m pip install --quiet --upgrade pip
venv\Scripts\python.exe -m pip install --quiet -r requirement.txt || goto :fail

REM ---- 4. .env ----
echo [4/5] Settings file
venv\Scripts\python.exe demo_setup\make_env.py || goto :fail

REM ---- 5. Demo database ----
echo [5/5] Building demo database (takes 2-5 minutes)...
venv\Scripts\python.exe demo_setup\build_demo_db.py
if errorlevel 3 if not errorlevel 4 (
    echo Restarting SQL Server so SQL logins are enabled...
    net stop "MSSQL$SQLEXPRESS" /y >nul
    net start "MSSQL$SQLEXPRESS" >nul
    goto :done
)
if errorlevel 1 goto :fail

:done
echo.
echo ============================================================
echo  Setup complete.
echo  Start the app:  double-click demo_setup\start_demo.bat
echo  Open:           http://localhost:5000
echo  HR login:       hr_manager / hr123     Admin: admin / admin123
echo  Employee login: Employee tab, ID e.g. 1010
echo ============================================================
pause
exit /b 0

:fail
echo.
echo [!] Setup failed - see the messages above.
pause
exit /b 1
