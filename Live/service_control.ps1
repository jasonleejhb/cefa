# CEFA Live Unified Service Controller
param (
    [Parameter(Mandatory=$false)]
    [ValidateSet("start", "stop", "restart", "status")]
    [string]$Action = "status"
)

$liveDir = "C:\Apps\CEFA\Live"
$pythonExe = "C:\Users\Administrator\AppData\Local\Programs\Python\Python315\python.exe"
$caddyExe = Join-Path $liveDir "caddy.exe"
$caddyfile = Join-Path $liveDir "Caddyfile"
$duckDnsScript = Join-Path $liveDir "update_duckdns.ps1"

function Get-PortProcessId($port) {
    try {
        $conn = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($conn) {
            return $conn.OwningProcess
        }
    } catch {}
    return $null
}

function Start-CEFALive {
    Write-Host "========================================================" -ForegroundColor Cyan
    Write-Host " Starting CEFA Live Services (Port 8050)..." -ForegroundColor Cyan
    Write-Host "========================================================" -ForegroundColor Cyan

    # 1. Update DuckDNS IP
    if (Test-Path $duckDnsScript) {
        Write-Host "[1/3] Updating DuckDNS IP for cefa.serenitydemo.duckdns.org..." -ForegroundColor Cyan
        try {
            & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $duckDnsScript | Out-Null
            Write-Host "      DuckDNS update completed." -ForegroundColor Green
        } catch {
            Write-Host "      DuckDNS update notice: $_" -ForegroundColor Yellow
        }
    }

    $logDir = Join-Path $liveDir "logs"
    if (-not (Test-Path $logDir)) { New-Item -ItemType Directory -Path $logDir -Force | Out-Null }

    # 2. Start Live Backend (Port 8051)
    Write-Host "[2/3] Checking CEFA Live Backend (Port 8051)..." -ForegroundColor Cyan
    $pyPid = Get-PortProcessId 8051
    if (-not $pyPid) {
        Write-Host "      Starting FastAPI backend on port 8051..." -ForegroundColor Yellow
        $psiPy = New-Object System.Diagnostics.ProcessStartInfo
        $psiPy.FileName = $pythonExe
        $psiPy.Arguments = "`"$liveDir\main.py`" 8051"
        $psiPy.WorkingDirectory = $liveDir
        $psiPy.UseShellExecute = $true
        $psiPy.WindowStyle = [System.Diagnostics.ProcessWindowStyle]::Hidden
        $procPy = [System.Diagnostics.Process]::Start($psiPy)
        Start-Sleep -Seconds 3
        $pyPid = Get-PortProcessId 8051
        if ($pyPid) {
            Write-Host "      Backend started successfully (PID: $pyPid)." -ForegroundColor Green
        } else {
            Write-Host "      Backend starting in background..." -ForegroundColor Yellow
        }
    } else {
        Write-Host "      CEFA Live Backend is already running (PID: $pyPid)." -ForegroundColor Green
    }

    # 3. Start Caddy Reverse Proxy (Port 8050)
    Write-Host "[3/3] Checking Caddy HTTPS Proxy (Port 8050)..." -ForegroundColor Cyan
    $caddyPid = Get-PortProcessId 8050
    if (-not $caddyPid) {
        Write-Host "      Starting Caddy HTTPS Proxy on port 8050..." -ForegroundColor Yellow
        try {
            & $caddyExe start --config $caddyfile | Out-Null
            Start-Sleep -Seconds 2
            $caddyPid = Get-PortProcessId 8050
            if ($caddyPid) {
                Write-Host "      Caddy HTTPS Proxy started successfully (PID: $caddyPid)." -ForegroundColor Green
            } else {
                Write-Host "      Caddy starting in background..." -ForegroundColor Yellow
            }
        } catch {
            Write-Host "      Caddy start error: $_" -ForegroundColor Red
        }
    } else {
        try {
            & $caddyExe reload --config $caddyfile | Out-Null
            Write-Host "      Caddy HTTPS Proxy is already running (PID: $caddyPid) and config reloaded." -ForegroundColor Green
        } catch {
            Write-Host "      Caddy HTTPS Proxy is already running (PID: $caddyPid)." -ForegroundColor Green
        }
    }
}

function Stop-CEFALive {
    Write-Host "========================================================" -ForegroundColor Yellow
    Write-Host " Stopping CEFA Live Services..." -ForegroundColor Yellow
    Write-Host "========================================================" -ForegroundColor Yellow

    # 1. Stop Port 8051 (Live Backend)
    $pyPid = Get-PortProcessId 8051
    if ($pyPid) {
        Write-Host "  Stopping Backend on port 8051 (PID: $pyPid)..." -ForegroundColor Yellow
        try {
            & taskkill.exe /F /T /PID $pyPid | Out-Null
        } catch {
            Stop-Process -Id $pyPid -Force -ErrorAction SilentlyContinue
        }
    }

    # 2. Stop Port 8050 (Caddy Proxy)
    $caddyPid = Get-PortProcessId 8050
    if ($caddyPid) {
        Write-Host "  Stopping Caddy HTTPS Proxy on port 8050 (PID: $caddyPid)..." -ForegroundColor Yellow
        try {
            & $caddyExe stop | Out-Null
        } catch {}
        try {
            & taskkill.exe /F /T /PID $caddyPid | Out-Null
        } catch {
            Stop-Process -Id $caddyPid -Force -ErrorAction SilentlyContinue
        }
    }

    Write-Host "  CEFA Live services stopped." -ForegroundColor Green
}

function Show-CEFAStatus {
    Write-Host "========================================================" -ForegroundColor Cyan
    Write-Host " CEFA Live Service Status" -ForegroundColor Cyan
    Write-Host "========================================================" -ForegroundColor Cyan

    $pyPid = Get-PortProcessId 8051
    if ($pyPid) {
        Write-Host "  Backend Server (Port 8051): RUNNING (PID: $pyPid)" -ForegroundColor Green
    } else {
        Write-Host "  Backend Server (Port 8051): STOPPED" -ForegroundColor Red
    }

    $caddyPid = Get-PortProcessId 8050
    if ($caddyPid) {
        Write-Host "  Caddy HTTPS (Port 8050)   : RUNNING (PID: $caddyPid)" -ForegroundColor Green
        Write-Host "  URL                       : https://cefa.serenedemo.duckdns.org:8050" -ForegroundColor Cyan
        Write-Host "  URL (Alt)                 : https://cefa.serenitydemo.duckdns.org:8050" -ForegroundColor Cyan
        Write-Host "  URL (Local)               : https://localhost:8050" -ForegroundColor Cyan
    } else {
        Write-Host "  Caddy HTTPS (Port 8050)   : STOPPED" -ForegroundColor Red
    }
}

switch ($Action) {
    "start"   { Start-CEFALive; Start-Sleep -Seconds 1; Show-CEFAStatus }
    "stop"    { Stop-CEFALive; Start-Sleep -Seconds 1; Show-CEFAStatus }
    "restart" { Stop-CEFALive; Start-Sleep -Seconds 2; Start-CEFALive; Start-Sleep -Seconds 1; Show-CEFAStatus }
    "status"  { Show-CEFAStatus }
}
