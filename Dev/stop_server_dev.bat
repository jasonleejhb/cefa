@echo off
title Stop CEFA Dev Server (Port 8052)
echo ========================================================
echo Stopping CEFA Dev Server on Port 8052...
echo ========================================================

powershell -NoProfile -ExecutionPolicy Bypass -Command "$conns = Get-NetTCPConnection -LocalPort 8052 -State Listen -ErrorAction SilentlyContinue; if ($conns) { $pids = $conns | Select-Object -ExpandProperty OwningProcess -Unique; foreach ($pidVal in $pids) { $proc = Get-CimInstance Win32_Process -Filter \"ProcessId=$pidVal\" -ErrorAction SilentlyContinue; if ($proc -and $proc.ParentProcessId) { $parent = Get-CimInstance Win32_Process -Filter \"ProcessId=$($proc.ParentProcessId)\" -ErrorAction SilentlyContinue; if ($parent -and $parent.Name -like 'python*') { Stop-Process -Id $parent.ProcessId -Force -ErrorAction SilentlyContinue; Write-Host ('Stopped reloader process ID ' + $parent.ProcessId) } }; Stop-Process -Id $pidVal -Force -ErrorAction SilentlyContinue; Write-Host ('Successfully stopped process ID ' + $pidVal) } } else { Write-Host 'No running server found on port 8052.' }"

echo.
echo CEFA Dev Server stopped.
pause
