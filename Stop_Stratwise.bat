@echo off
title Stop Stratwise
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0launcher\stratwise_launcher.ps1" -Action stop
echo.
pause
exit /b 0
