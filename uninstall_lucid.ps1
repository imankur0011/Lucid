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
            foreach ($rawLine in (Get-Content "$envFile" -ErrorAction SilentlyContinue)) {
                $ln = $rawLine.Trim()
                if (-not $ln -or $ln.StartsWith("#") -or -not $ln.Contains("=")) { continue }
                $idx = $ln.IndexOf("=")
                $k = $ln.Substring(0, $idx).Trim()
                $v = $ln.Substring($idx + 1).Trim()
                if (($v.StartsWith('"') -and $v.EndsWith('"') -and $v.Length -ge 2) -or ($v.StartsWith("'") -and $v.EndsWith("'") -and $v.Length -ge 2)) {
                    $v = $v.Substring(1, $v.Length - 2)
                }
                if ($k -eq "POSTGRES_HOST" -and $v) { $pgHost = $v }
                elseif ($k -eq "POSTGRES_PORT" -and $v -match "^\d+$") { $pgPort = $v }
                elseif ($k -eq "POSTGRES_DB" -and $v) { $pgDb = $v }
                elseif ($k -eq "POSTGRES_USER" -and $v) { $pgUser = $v }
                elseif ($k -eq "POSTGRES_PASSWORD" -and $v) { $env:PGPASSWORD = $v }
            }
        }

        if ($pgDb -in @("postgres", "template0", "template1", "rdsadmin", "")) {
            Write-Host "   [ABORT] Refusing to drop protected system database '$pgDb'." -ForegroundColor Red
            exit 1
        }

        $psqlCmd = Get-Command psql -ErrorAction SilentlyContinue
        if (-not $psqlCmd) {
            $psqlFallback = Get-ChildItem -Path "C:\Program Files\PostgreSQL\*\bin\psql.exe" -ErrorAction SilentlyContinue | Select-Object -First 1
            if ($psqlFallback) { $psqlCmd = $psqlFallback.FullName }
        } else {
            $psqlCmd = $psqlCmd.Source
        }

        $pgDumpCmd = Get-Command pg_dump -ErrorAction SilentlyContinue
        if (-not $pgDumpCmd) {
            $pgDumpFallback = Get-ChildItem -Path "C:\Program Files\PostgreSQL\*\bin\pg_dump.exe" -ErrorAction SilentlyContinue | Select-Object -First 1
            if ($pgDumpFallback) { $pgDumpCmd = $pgDumpFallback.FullName }
        } else {
            $pgDumpCmd = $pgDumpCmd.Source
        }

        $dbExists = $false
        if ($psqlCmd) {
            $existsOut = ("SELECT 1 FROM pg_database WHERE datname = :'target_db';" | & $psqlCmd -h "$pgHost" -p "$pgPort" -U "$pgUser" -d postgres -v target_db="$pgDb" -Atq 2>$null)
            $dbExists = ($existsOut -eq "1")
        }

        if ($dbExists) {
            $fpCount = (& $psqlCmd -h "$pgHost" -p "$pgPort" -U "$pgUser" -d "$pgDb" -Atq -c "SELECT count(*) FROM information_schema.tables WHERE table_schema='public' AND table_name IN ('investor_portfolios','risk_questions','securities');" 2>$null)
            if ("$fpCount".Trim() -ne "3") {
                Write-Host "   [ABORT] Safety Block: Database '$pgDb' does not match Lucid's schema (found $fpCount/3 fingerprint tables). Refusing to drop third-party DB." -ForegroundColor Red
                exit 1
            }
            if (-not $pgDumpCmd) {
                Write-Host "   [ABORT] Safety Block: pg_dump not found; refusing to drop '$pgDb' without verified backup." -ForegroundColor Red
                exit 1
            }

            $bakFile = Join-Path $HOME ("lucid_pre_uninstall_backup_{0}.sql" -f (Get-Date -Format "yyyyMMdd_HHmmss"))
            & $pgDumpCmd -h "$pgHost" -p "$pgPort" -U "$pgUser" --no-owner --no-acl -f "$bakFile" "$pgDb" 2>$null
            if ($LASTEXITCODE -ne 0 -or -not (Test-Path "$bakFile") -or ((Get-Item "$bakFile").Length -eq 0)) {
                Remove-Item "$bakFile" -Force -ErrorAction SilentlyContinue
                Write-Host "   [ABORT] Safety Block: Backup failed for '$pgDb'. Destructive drop aborted!" -ForegroundColor Red
                exit 1
            }
            & icacls "$bakFile" /inheritance:r /grant:r "${env:USERNAME}:F" 2>$null | Out-Null
            Write-Host "   [OK] Saved access-restricted pre-drop SQL backup at: $bakFile" -ForegroundColor Cyan

            "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = :'target_db' AND pid <> pg_backend_pid();" | & $psqlCmd -U "$pgUser" -h "$pgHost" -p "$pgPort" -d postgres -v ON_ERROR_STOP=1 -v target_db="$pgDb" 2>$null | Out-Null
            'DROP DATABASE IF EXISTS :"target_db";' | & $psqlCmd -U "$pgUser" -h "$pgHost" -p "$pgPort" -d postgres -v ON_ERROR_STOP=1 -v target_db="$pgDb" 2>$null | Out-Null
            if ($LASTEXITCODE -ne 0) {
                Write-Host "   [ABORT] Failed to drop '$pgDb'. Leaving .env intact." -ForegroundColor Red
                exit 1
            }
            Write-Host "   [OK] Purged '$pgDb' safely after backup." -ForegroundColor Yellow
        } else {
            Write-Host "   [INFO] Database '$pgDb' not found on ${pgHost}:${pgPort}; skipping DB drop." -ForegroundColor Cyan
        }

        Remove-Item "$envFile" -Force -ErrorAction SilentlyContinue
        Get-ChildItem -Path (Join-Path $TargetDir "logs") -Filter "*.log" -ErrorAction SilentlyContinue | Remove-Item -Force -ErrorAction SilentlyContinue
        Write-Host "   [OK] Removed '.env' and log files." -ForegroundColor Yellow
    } else {
        Write-Host "   [INFO] Purge aborted (confirmation did not match). Preserving PostgreSQL database & '.env'." -ForegroundColor Green
    }
} else {
    Write-Host "   [OK] Preserved 'portfolio_dev', '.env', and user data." -ForegroundColor Green
}

Write-Host "`n======================================================================" -ForegroundColor Green
Write-Host "[OK] Lucid uninstall completed safely." -ForegroundColor Green
Write-Host "======================================================================" -ForegroundColor Green
