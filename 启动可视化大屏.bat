@echo off
chcp 65001 >nul
title Job Market Dashboard Launcher
cd /d "%~dp0"

echo ============================================
echo   Employment Market Dashboard Launcher
echo ============================================
echo.

set "PY=%USERPROFILE%\.workbuddy\binaries\python\versions\3.13.12\python.exe"

if not exist "%PY%" (
    echo [ERROR] Python not found: %PY%
    echo Please install dependencies first.
    pause
    exit /b 1
)

echo [1/3] Starting backend service (uvicorn)...
start "Dashboard Server - keep this window open" /MIN "%PY%" -m uvicorn src.dashboard.app:app --host 127.0.0.1 --port 8000

echo [2/3] Waiting for service to be ready...
timeout /t 6 /nobreak >nul

echo [3/3] Opening browser...
start "" "http://127.0.0.1:8000/"

echo.
echo Launched! Browser should open shortly.
echo To STOP the service: close the "Dashboard Server" window.
echo This launcher window can be closed safely.
timeout /t 5 >nul
