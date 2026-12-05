@echo off
setlocal enabledelayedexpansion

title CEFA Serenity 2.0 - MS Access to SQL Server Data Sync
color 0F

echo ===============================================================================
echo            CEFA - MS ACCESS TO SQL SERVER DATA SYNCHRONIZATION
echo ===============================================================================
echo.
echo Source MS Access DB : C:\Apps\CEFA\Serenity v3.56.accdb (Linked Tables)
echo Target SQL Server DB: .\SQLEXPRESS - Database: CEFA
echo.
echo Starting database synchronization...
echo ===============================================================================
echo.

:: Check for python
where python >nul 2>nul
if %ERRORLEVEL% neq 0 (
    echo [ERROR] Python was not found in your system PATH.
    echo Please ensure Python 3.10+ is installed and added to PATH.
    echo.
    pause
    exit /b 1
)

:: Run synchronization script
python "%~dp0sync_access_to_sql.py"

if %ERRORLEVEL% equ 0 (
    echo.
    echo ===============================================================================
    echo [SUCCESS] All MS Access linked tables synced successfully to SQL Server (CEFA).
    echo ===============================================================================
) else (
    echo.
    echo ===============================================================================
    echo [ERROR] Synchronization finished with errors (Exit Code: %ERRORLEVEL%).
    echo Please review the log output above.
    echo ===============================================================================
)

echo.
pause
