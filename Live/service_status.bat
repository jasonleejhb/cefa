@echo off
title CEFA Live Service Status
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "service_control.ps1" -Action status
pause
