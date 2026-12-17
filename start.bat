@echo off
chcp 65001 >nul
title Cooking Guide
cd /d "%~dp0"

echo ============================================
echo   Starting Cooking Guide website...
echo ============================================
echo.

REM --- 1. Check Python ---
where python >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Python not found.
    echo Install it from python.org and tick "Add python.exe to PATH".
    echo.
    pause
    exit /b 1
)

REM --- 2. Create virtual environment if missing ---
if not exist .venv\Scripts\python.exe (
    echo [1/4] Creating virtual environment...
    python -m venv .venv
    if errorlevel 1 (
        echo [ERROR] Failed to create virtual environment.
        pause
        exit /b 1
    )
)

set "PY=.venv\Scripts\python.exe"

REM --- 3. Install Flask if missing ---
"%PY%" -c "import flask" >nul 2>nul
if errorlevel 1 (
    echo [2/4] Installing Flask...
    "%PY%" -m pip install -q -r requirements.txt
    if errorlevel 1 (
        echo [ERROR] Failed to install dependencies. Check internet connection.
        pause
        exit /b 1
    )
) else (
    echo [2/4] Flask already installed.
)

REM --- 4. Admin account ---
echo [3/4] Checking administrator account...
"%PY%" create_admin.py --if-missing

REM --- 5. Photos ---
echo [4/4] Checking dish photos...
"%PY%" fetch_photos.py

REM --- 6. Open browser and start server ---
echo.
echo ============================================
echo   Site running at: http://127.0.0.1:5000
echo   To stop: close this window or press Ctrl+C
echo ============================================
echo.

start "" cmd /c "timeout /t 3 /nobreak >nul & start http://127.0.0.1:5000"

"%PY%" app.py

echo.
echo [Server stopped]
pause
