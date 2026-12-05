@echo off
title CEFA Dev Server (Port 8052)
echo ========================================================
echo Starting CEFA Dev Web Server on http://localhost:8052
echo Continuing Education for Africa - Serenity 2.0
echo ========================================================
cd /d "%~dp0"
python main.py
pause
