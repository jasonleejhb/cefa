@echo off
title Start CEFA Live Services
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "service_control.ps1" -Action start
pause
