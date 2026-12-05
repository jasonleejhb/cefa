# DuckDNS IP Updater for cefa.serenitydemo.duckdns.org
$domain = "serenitydemo"
$tokenFile = Join-Path $PSScriptRoot "duckdns_token.txt"
$logFile = Join-Path $PSScriptRoot "duckdns.log"

if (-not (Test-Path $tokenFile)) {
    Write-Host "[ERROR] Token file not found: $tokenFile" -ForegroundColor Red
    exit 1
}

$rawContent = Get-Content $tokenFile
$token = ""
foreach ($line in $rawContent) {
    $clean = ("$line").Trim()
    if ($clean -and -not $clean.StartsWith("#")) {
        $token = $clean
        break
    }
}

if (-not $token) {
    Write-Host "[WARNING] Please set your DuckDNS token in: $tokenFile" -ForegroundColor Yellow
    exit 0
}

$url = "https://www.duckdns.org/update?domains=$domain&token=$token&ip="
try {
    $timestamp = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
    $response = (curl.exe -s --max-time 10 $url).Trim()
    $logEntry = "[$timestamp] DuckDNS Update ($domain): $response"
    Add-Content -Path $logFile -Value $logEntry
    
    if ($response -eq "OK") {
        Write-Host "[SUCCESS] DuckDNS updated successfully: $domain.duckdns.org" -ForegroundColor Green
    } else {
        Write-Host "[WARNING] DuckDNS returned: $response" -ForegroundColor Yellow
    }
} catch {
    Write-Host "[ERROR] Failed to update DuckDNS: $_" -ForegroundColor Red
}
