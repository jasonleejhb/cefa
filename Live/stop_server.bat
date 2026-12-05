@echo off
title Stop CEFA Dev Server (Port 8050)
echo ========================================================
echo Stopping CEFA Dev Server on Port 8050...
echo ========================================================

powershell -ExecutionPolicy Bypass -Command "$conns = Get-NetTCPConnection -LocalPort 8050 -ErrorAction SilentlyContinue; if ($conns) { $conns | ForEach-Object { try { Stop-Process -Id $_.OwningProcess -Force -ErrorAction SilentlyContinue; Write-Host ('Successfully stopped process ID ' + $_.OwningProcess) } catch {} } } else { Write-Host 'No running server found on port 8050.' }"

echo.
echo CEFA Dev Server stopped.
pause
