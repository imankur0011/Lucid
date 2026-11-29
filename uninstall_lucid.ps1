# ==============================================================================
# Lucid - Safe Uninstaller & Environment Cleanup (Windows PowerShell)
# By default, stops Lucid services and removes recreatable build/venv caches
# while PRESERVING PostgreSQL user data ('portfolio_dev'), '.env', and backups.
# Pass -PurgeData (and confirm interactively) to permanently remove database/data.
# ==============================================================================
param(
    [switch]$PurgeData = $false,
    [switch]$ForcePurgeData = $false
)

$ErrorActionPreference = "SilentlyContinue"
try {
    [Console]::OutputEncoding = [System.Text.Encoding]::UTF8
    [Console]::InputEncoding = [System.Text.Encoding]::UTF8
} catch {}

Write-Host "======================================================================" -ForegroundColor Cyan
Write-Host "             LUCID - APPLICATION UNINSTALL & CLEANUP                  " -ForegroundColor Cyan
Write-Host "======================================================================" -ForegroundColor Cyan

$TargetDir = if ((Test-Path ".\backend\requirements.txt") -and (Test-Path ".\scripts\init_database.py")) {
    (Get-Location).Path
} elseif (Test-Path (Join-Path $HOME "Lucid\backend\requirements.txt")) {
    Join-Path $HOME "Lucid"
} else {
    (Get-Location).Path
}

Write-Host "`nPlanned removals in '$TargetDir':" -ForegroundColor White
Write-Host "  - Lucid backend/frontend processes & .lucid_*.pid files"
Write-Host "  - Python .venv, .pytest_cache, and __pycache__ folders"
Write-Host "  - frontend\node_modules and frontend\.next build artifacts"
if ($PurgeData) {
    Write-Host "  - [DESTRUCTIVE OPT-IN] PostgreSQL database 'portfolio_dev', '.env', and 'logs\*.log'" -ForegroundColor Red
} else {
    Write-Host "`nPreserved user data (untouched unless -PurgeData is passed):" -ForegroundColor Green
    Write-Host "  + PostgreSQL database 'portfolio_dev' (portfolios, assessments, history)" -ForegroundColor Green
    Write-Host "  + '.env' secrets/API configuration and 'database\backups' / 'logs'" -ForegroundColor Green
}

Write-Host "`n[1/4] Stopping Lucid processes safely..." -ForegroundColor White
$stopScript = Join-Path $TargetDir "stop_lucid.ps1"
if (Test-Path $stopScript) {
    & powershell -ExecutionPolicy Bypass -File "$stopScript"
}
Write-Host "   [OK] Lucid shutdown step completed." -ForegroundColor Green

Write-Host "`n[2/4] Cleaning Python virtual environment & caches..." -ForegroundColor White
$venvPath = Join-Path $TargetDir ".venv"
$pytestPath = Join-Path $TargetDir ".pytest_cache"
if (Test-Path $venvPath) { Remove-Item "$venvPath" -Recurse -Force -ErrorAction SilentlyContinue }
if (Test-Path $pytestPath) { Remove-Item "$pytestPath" -Recurse -Force -ErrorAction SilentlyContinue }
Get-ChildItem -Path "$TargetDir" -Recurse -Directory -Filter "__pycache__" -ErrorAction SilentlyContinue | Remove-Item -Recurse -Force -ErrorAction SilentlyContinue
Write-Host "   [OK] Removed .venv and Python cache artifacts." -ForegroundColor Green

Write-Host "`n[3/4] Cleaning Frontend node_modules & Next.js build artifacts..." -ForegroundColor White
$nodeMod = Join-Path $TargetDir "frontend\node_modules"
$nextDir = Join-Path $TargetDir "frontend\.next"
if (Test-Path $nodeMod) { Remove-Item "$nodeMod" -Recurse -Force -ErrorAction SilentlyContinue }
if (Test-Path $nextDir) { Remove-Item "$nextDir" -Recurse -Force -ErrorAction SilentlyContinue }
Write-Host "   [OK] Removed frontend\node_modules and frontend\.next." -ForegroundColor Green

Write-Host "`n[4/4] User Data & Configuration Handling..." -ForegroundColor White
if ($PurgeData) {
    $confirmed = $ForcePurgeData
    if (-not $confirmed) {
        $resp = Read-Host "WARNING: Type 'DELETE LUCID DATA' to permanently drop database 'portfolio_dev' and remove '.env'"
        $confirmed = ($resp -eq "DELETE LUCID DATA")
    }
    if ($confirmed) {
        $pgHost = "127.0.0.1"
        $pgPort = "5432"
        $pgDb = "portfolio_dev"
        $pgUser = "postgres"
        $envFile = Join-Path $TargetDir ".env"
        if (Test-Path "$envFile") {
            foreach ($ln in (Get-Content "$envFile" -ErrorAction SilentlyContinue)) {
                if ($ln -match "^\s*POSTGRES_HOST\s*=\s*([^\s#]+)") { $pgHost = $matches[1].Trim('"').Trim("'") }
                if ($ln -match "^\s*POSTGRES_PORT\s*=\s*(\d+)") { $pgPort = $matches[1] }
                if ($ln -match "^\s*POSTGRES_DB\s*=\s*([^\s#]+)") { $pgDb = $matches[1].Trim('"').Trim("'") }
                if ($ln -match "^\s*POSTGRES_USER\s*=\s*([^\s#]+)") { $pgUser = $matches[1].Trim('"').Trim("'") }
                if ($ln -match "^\s*POSTGRES_PASSWORD\s*=\s*(.*)$") {
                    $pgPass = $matches[1].Trim().Trim('"').Trim("'")
                    if ($pgPass) { $env:PGPASSWORD = $pgPass }
                }
            }
        }

        $bakFile = Join-Path $HOME ("lucid_pre_uninstall_backup_{0}.sql" -f (Get-Date -Format "yyyyMMdd_HHmmss"))
        if (Get-Command pg_dump -ErrorAction SilentlyContinue) {
            try {
                & pg_dump -h "$pgHost" -p "$pgPort" -U "$pgUser" --no-owner --no-acl "$pgDb" > "$bakFile" 2>$null
                if ((Test-Path "$bakFile") -and ((Get-Item "$bakFile").Length -gt 0)) {
                    Write-Host "   [OK] Saved safety pre-drop SQL backup at: $bakFile" -ForegroundColor Cyan
                } else {
                    Remove-Item "$bakFile" -Force -ErrorAction SilentlyContinue
                }
            } catch {}
        }
        $dropSql = "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = '$pgDb'; DROP DATABASE IF EXISTS `"$pgDb`";"
        if (Get-Command psql -ErrorAction SilentlyContinue) {
            & psql -U "$pgUser" -h "$pgHost" -p "$pgPort" -d postgres -c "$dropSql" 2>$null | Out-Null
        } else {
            $psqlFallback = Get-ChildItem -Path "C:\Program Files\PostgreSQL\*\bin\psql.exe" -ErrorAction SilentlyContinue | Select-Object -First 1
            if ($psqlFallback) { & $psqlFallback.FullName -U "$pgUser" -h "$pgHost" -p "$pgPort" -d postgres -c "$dropSql" 2>$null | Out-Null }
        }
        Remove-Item "$envFile" -Force -ErrorAction SilentlyContinue
        Get-ChildItem -Path (Join-Path $TargetDir "logs") -Filter "*.log" -ErrorAction SilentlyContinue | Remove-Item -Force -ErrorAction SilentlyContinue
        Write-Host "   [OK] Purged '$pgDb', '.env', and logs as requested." -ForegroundColor Yellow
    } else {
        Write-Host "   [INFO] Purge aborted (confirmation did not match). Preserving PostgreSQL database & '.env'." -ForegroundColor Green
    }
} else {
    Write-Host "   [OK] Preserved 'portfolio_dev', '.env', and user data." -ForegroundColor Green
}

Write-Host "`n======================================================================" -ForegroundColor Green
Write-Host "[OK] Lucid uninstall completed safely." -ForegroundColor Green
Write-Host "======================================================================" -ForegroundColor Green
