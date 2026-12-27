# ==============================================================================
# Lucid - Service Stop Script (Windows PowerShell)
# Gracefully terminates Lucid Backend and Frontend services on Windows.
# ==============================================================================
# Usage:
#   powershell -ExecutionPolicy Bypass -File .\stop_lucid.ps1
# ==============================================================================

$RootDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $RootDir

Write-Host "======================================================================" -ForegroundColor Cyan
Write-Host "                    LUCID SERVICE STOP UTILITY                        " -ForegroundColor Cyan
Write-Host "======================================================================" -ForegroundColor Cyan

$stoppedAnything = $false

# Stops the process recorded in the given PID file if running, then removes the PID file.
function Stop-ByPidFile {
    param([string]$serviceName, [string]$pidFileName)
    $pidFile = Join-Path $RootDir $pidFileName
    if (Test-Path $pidFile) {
        $procId = (Get-Content $pidFile -Raw).Trim()
        if ($procId -match '^\d+$') {
            try {
                $proc = Get-Process -Id [int]$procId -ErrorAction SilentlyContinue
                if ($proc) {
                    Write-Host "   Stopping $serviceName (PID: $procId)..."
                    Stop-Process -Id [int]$procId -Force -ErrorAction SilentlyContinue
                    Write-Host "   [OK] $serviceName stopped." -ForegroundColor Green
                    $script:stoppedAnything = $true
                }
            } catch {}
        }
        Remove-Item -Path $pidFile -Force -ErrorAction SilentlyContinue
    }
}

# Terminates any Lucid-owned TCP listener on the given port while leaving unrelated processes untouched.
function Stop-ByPort {
    param([string]$serviceName, [int]$port)
    try {
        $conns = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
        foreach ($c in $conns) {
            $procId = $c.OwningProcess
            if ($procId -gt 0) {
                $cmdLine = ""
                try {
                    $wmi = Get-CimInstance Win32_Process -Filter "ProcessId=$procId" -ErrorAction SilentlyContinue
                    if ($wmi -and $wmi.CommandLine) { $cmdLine = $wmi.CommandLine }
                } catch {}
                if ($cmdLine -match "uvicorn|backend\.main|broker_app\.main|next|node\.exe.*3000" -or $cmdLine -like "*$RootDir*") {
                    Write-Host "   Releasing port $port (Lucid PID: $procId - $serviceName)..."
                    Stop-Process -Id $procId -Force -ErrorAction SilentlyContinue
                    Write-Host "   [OK] Port $port released." -ForegroundColor Green
                    $script:stoppedAnything = $true
                } else {
                    Write-Host "   [WARN] Leaving non-Lucid listener on port $port untouched (PID: $procId)." -ForegroundColor Yellow
                }
            }
        }
    } catch {}
}

Write-Host "`n[1/2] Terminating Lucid Processes by PID file..." -ForegroundColor White
Stop-ByPidFile "External Broker Host" ".lucid_broker.pid"
Stop-ByPidFile "Lucid Frontend" ".lucid_frontend.pid"
Stop-ByPidFile "Lucid Backend" ".lucid_backend.pid"

Write-Host "`n[2/2] Checking Ports 8000, 3000, and 4000 for Remaining Listeners..." -ForegroundColor White
Stop-ByPort "FastAPI Backend" 8000
Stop-ByPort "Next.js Frontend" 3000
Stop-ByPort "External Broker Host" 4000

Write-Host ""
if ($stoppedAnything) {
    Write-Host "[OK] All Lucid application services have been stopped successfully." -ForegroundColor Green
} else {
    Write-Host "[INFO] No running Lucid services were found on ports 8000, 3000, or 4000." -ForegroundColor Yellow
}

Write-Host "Note: PostgreSQL database server remains untouched and running." -ForegroundColor Cyan
Write-Host "======================================================================" -ForegroundColor Cyan

