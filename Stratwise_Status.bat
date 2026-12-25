@echo off
title Stratwise Status
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0launcher\stratwise_launcher.ps1" -Action status
echo.
pause
exit /b 0
