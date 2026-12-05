@echo off
REM ============================================
REM VES HRMS Backend - Auto-start Script
REM Starts Flask backend on 0.0.0.0:5000
REM ============================================

cd /d "d:\HRApplicaiton\GLA_HR_Applications"

REM Activate virtual environment
if exist "venv\Scripts\activate.bat" (
    call venv\Scripts\activate.bat
) else (
    echo ERROR: Virtual environment not found
    pause
    exit /b 1
)

echo [VES HRMS] Starting on http://0.0.0.0:5000 ...
python app.py
