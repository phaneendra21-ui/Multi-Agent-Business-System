@echo off
title Start Stratwise
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0launcher\stratwise_launcher.ps1" -Action start
if errorlevel 1 (
    echo.
    echo Stratwise failed to start. Review the message and logs above.
    pause
    exit /b 1
)
timeout /t 3 >nul
exit /b 0
