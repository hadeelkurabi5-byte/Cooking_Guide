@echo off
title Cooking Guide - Phone (HTTPS)
cd /d "%~dp0"

where ssh >nul 2>nul
if errorlevel 1 (
    echo [ERROR] ssh was not found.
    echo Enable it from: Settings ^> Apps ^> Optional features ^> Add a feature ^> OpenSSH Client
    echo.
    pause
    exit /b 1
)

set "PY=.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=python"

REM The site is now reachable from the internet: turn debug off so error pages are not exposed.
set DEBUG=0

echo [1/2] Starting the app locally...
start "CookingGuideServer" /min "%PY%" app.py
timeout /t 4 /nobreak >nul

echo [2/2] Opening a secure (https) link on the internet...
echo.
echo ================================================================
echo   1) Copy the https://...serveousercontent.com link shown below
echo   2) Open it on your phone, then choose "Install app" / "Add to Home screen"
echo   3) Keep this window open while you use the app
echo.
echo   Note: the link changes every time you run this file.
echo   To stop everything: close this window.
echo ================================================================
echo.

ssh -T -o StrictHostKeyChecking=no -o UserKnownHostsFile=NUL -o ExitOnForwardFailure=yes -o ServerAliveInterval=30 -R 80:127.0.0.1:5000 serveo.net

echo.
echo [tunnel stopped]
pause
