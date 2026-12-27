@echo off
setlocal
cd /d "%~dp0"

set "PSEXE=pwsh"
where pwsh >nul 2>nul
if errorlevel 1 set "PSEXE=powershell"

"%PSEXE%" -NoProfile -ExecutionPolicy Bypass -File "%~dp0run_all.ps1" %*
set "CODE=%ERRORLEVEL%"

echo.
if "%CODE%"=="0" (echo [DONE] pipeline finished) else (echo [FAILED] exit code %CODE%)
pause
exit /b %CODE%
