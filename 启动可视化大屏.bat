@echo off
chcp 65001 >nul
title Employment Market Dashboard Launcher
cd /d "%~dp0"

echo ============================================
echo   Employment Market Dashboard Launcher
echo ============================================
echo.

if exist "%~dp0.venv\Scripts\python.exe" (
    set "PY=%~dp0.venv\Scripts\python.exe"
) else (
    set "PY=python"
)

where "%PY%" >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Python not found. Install Python 3.10+ and run: pip install -r requirements.txt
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
