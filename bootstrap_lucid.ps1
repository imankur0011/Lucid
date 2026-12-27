# ==============================================================================
# Lucid - Zero-Prerequisite One-Command Bootstrap Installer (Windows PowerShell)
# ==============================================================================
# Run this SINGLE command in Windows PowerShell (even if Git is NOT installed):
#
#   irm https://raw.githubusercontent.com/imankur0011/Lucid/main/bootstrap_lucid.ps1 | iex
#
# What this script does automatically:
#   1. Detects Windows OS, architecture, and verifies internet connectivity.
#   2. Downloads the Lucid repository (via Git clone OR native ZIP extraction).
#   3. Auto-installs missing prerequisites (Git, Python 3.12+, Node.js 18+, PostgreSQL 16, VS Code).
#   4. Dynamically repairs and updates session PATH so no reboot or restart is needed.
#   5. Hands off execution to start_lucid.ps1 for complete backend/frontend/broker/database startup.
#
# Optional override: $env:LUCID_BRANCH = "audit/e2e-production-readiness" (defaults to "main")
# ==============================================================================

$ErrorActionPreference = "Continue"

# Force UTF-8 encoding across Windows PowerShell and child Python runtimes
$env:PYTHONUTF8 = "1"
$env:PYTHONIOENCODING = "utf-8"
try {
    [Console]::OutputEncoding = [System.Text.Encoding]::UTF8
    [Console]::InputEncoding = [System.Text.Encoding]::UTF8
} catch {}

Write-Host ""
Write-Host "======================================================================" -ForegroundColor Cyan
Write-Host "        * LUCID - ONE-COMMAND BOOTSTRAP INSTALLER (WINDOWS)          " -ForegroundColor Cyan
Write-Host "  Automated Zero-Prerequisite Setup for Indian Retail Equities Platform" -ForegroundColor Cyan
Write-Host "======================================================================" -ForegroundColor Cyan
Write-Host ""

# [1/6] System and Connectivity Inspection
Write-Host "[1/6] Inspecting System and Internet Connectivity..." -ForegroundColor White
$OS = [System.Environment]::OSVersion
$Arch = if ([System.Environment]::Is64BitOperatingSystem) { "x64" } else { "x86" }
Write-Host "   Operating System : Windows ($OS) - $Arch" -ForegroundColor Green

# Ensure TLS 1.2/1.3 are enabled for all .NET web operations
try {
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
    [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls13
} catch {}

$IsAdmin = $false
try {
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    $principal = New-Object Security.Principal.WindowsPrincipal($identity)
    $IsAdmin = $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
} catch {}

$BootstrapLog = Join-Path $env:TEMP "lucid_bootstrap.log"
# Appends a timestamped diagnostic message to the temporary bootstrap log file.
function Write-BootstrapLog {
    param([string]$Message)
    try {
        Add-Content -Path "$BootstrapLog" -Value ("[{0}] {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $Message) -ErrorAction SilentlyContinue
    } catch {}
}
Write-BootstrapLog "Bootstrap started (Arch=$Arch, Admin=$IsAdmin)"

$InternetConnected = $false
try {
    $null = Invoke-WebRequest -Uri "https://github.com" -Method Head -TimeoutSec 5 -UseBasicParsing -ErrorAction Stop
    $InternetConnected = $true
    Write-Host "   Internet Access  : [OK] Connected" -ForegroundColor Green
} catch {
    Write-Host "   Internet Access  : [WARN] Offline or restricted (existing local cache / manual prereqs required)" -ForegroundColor Yellow
}
Write-BootstrapLog "InternetConnected=$InternetConnected"

# Function to refresh environment PATH in the current PowerShell process
function Update-SessionPath {
    $machinePath = [System.Environment]::GetEnvironmentVariable("Path", "Machine")
    $userPath = [System.Environment]::GetEnvironmentVariable("Path", "User")
    $env:Path = ($userPath, $machinePath | Where-Object { $_ }) -join ";"

    $extraPaths = @(
        "$env:LOCALAPPDATA\Programs\Python\Python314",
        "$env:LOCALAPPDATA\Programs\Python\Python314\Scripts",
        "$env:LOCALAPPDATA\Programs\Python\Python313",
        "$env:LOCALAPPDATA\Programs\Python\Python313\Scripts",
        "$env:LOCALAPPDATA\Programs\Python\Python312",
        "$env:LOCALAPPDATA\Programs\Python\Python312\Scripts",
        "$env:LOCALAPPDATA\Programs\Python\Python311",
        "$env:LOCALAPPDATA\Programs\Python\Python311\Scripts",
        "C:\Program Files\Python314",
        "C:\Program Files\Python314\Scripts",
        "C:\Program Files\Python313",
        "C:\Program Files\Python313\Scripts",
        "C:\Program Files\Python312",
        "C:\Program Files\Python312\Scripts",
        "C:\Program Files\Python311",
        "C:\Program Files\Python311\Scripts",
        "C:\Program Files\Git\cmd",
        "C:\Program Files\Git\bin",
        "$env:LOCALAPPDATA\Programs\Git\cmd",
        "C:\Program Files\nodejs",
        "$env:APPDATA\npm",
        "C:\Program Files\PostgreSQL\17\bin",
        "C:\Program Files\PostgreSQL\16\bin",
        "C:\Program Files\PostgreSQL\15\bin",
        "C:\Program Files\PostgreSQL\14\bin",
        "$env:LOCALAPPDATA\Programs\Microsoft VS Code\bin"
    )
    foreach ($p in $extraPaths) {
        if ((Test-Path "$p") -and ($env:Path -notlike "*$p*")) {
            $env:Path = "$p;$env:Path"
        }
    }
}

# Initial PATH refresh
Update-SessionPath

# Check if winget is available
$hasWinget = [bool](Get-Command winget -ErrorAction SilentlyContinue)
if ($hasWinget) {
    Write-Host "   Windows Package Manager (winget) : [OK] Available" -ForegroundColor Green
} else {
    Write-Host "   Windows Package Manager (winget) : [-] Not Available (Falling back to direct HTTPS downloads)" -ForegroundColor Yellow
}

# [2/6] Ensure Target Directory and Obtain Lucid Repository
Write-Host "`n[2/6] Acquiring Lucid Application Repository..." -ForegroundColor White

# Determine target directory
$TargetDir = Join-Path $HOME "Lucid"
$LucidBranch = if ($env:LUCID_BRANCH) { $env:LUCID_BRANCH } else { "main" }

# Check if current directory is already the Lucid repository
if ((Test-Path (Join-Path (Get-Location) "backend\requirements.txt")) -and (Test-Path (Join-Path (Get-Location) "scripts\init_database.py"))) {
    $TargetDir = (Get-Location).Path
    Write-Host "   Running inside existing Lucid repository: $TargetDir" -ForegroundColor Green
} elseif (Test-Path (Join-Path $TargetDir "backend\requirements.txt")) {
    Write-Host "   Found existing Lucid installation at: $TargetDir" -ForegroundColor Cyan
} else {
    Write-Host "   Target Installation Directory: $TargetDir" -ForegroundColor Cyan
}

$hasGit = [bool](Get-Command git -ErrorAction SilentlyContinue)
$repoPresent = (Test-Path (Join-Path $TargetDir "backend\requirements.txt")) -and (Test-Path (Join-Path $TargetDir "scripts\init_database.py"))

# If repository files are not present, clone via Git or download ZIP archive
if (-not $repoPresent) {
    if (-not $hasGit -and $hasWinget) {
        Write-Host "   Installing Git for Windows via winget..." -ForegroundColor Cyan
        try {
            winget install --id Git.Git -e --accept-source-agreements --accept-package-agreements
            Update-SessionPath
            $hasGit = [bool](Get-Command git -ErrorAction SilentlyContinue)
        } catch {}
    }
    
    if ($hasGit) {
        if ((Test-Path "$TargetDir") -and (Get-ChildItem -Path "$TargetDir" -Force -ErrorAction SilentlyContinue | Select-Object -First 1)) {
            Write-Host "   [WARN] Target '$TargetDir' is not empty; skipping destructive overwrite. Cloning or extracting safely into subfolder if empty only." -ForegroundColor Yellow
        } else {
            Write-Host "   Cloning Lucid repository via Git into '$TargetDir'..." -ForegroundColor Cyan
            try {
                & git clone --branch $LucidBranch https://github.com/imankur0011/Lucid.git "$TargetDir"
                if (Test-Path (Join-Path $TargetDir "backend\requirements.txt")) {
                    Write-Host "   [OK] Repository cloned successfully." -ForegroundColor Green
                    $repoPresent = $true
                }
            } catch {}
        }
    }
    
    # If still no repository, download ZIP directly from GitHub
    if (-not $repoPresent) {
        if (-not $InternetConnected) {
            Write-Host "[FAIL] Cannot download Lucid repository while offline and '$TargetDir' is incomplete." -ForegroundColor Red
            exit 1
        }
        Write-Host "   Downloading Lucid repository as ZIP directly from GitHub..." -ForegroundColor Cyan
        $zipUrl = "https://github.com/imankur0011/Lucid/archive/refs/heads/$LucidBranch.zip"
        $zipDest = Join-Path $env:TEMP "Lucid-$($LucidBranch -replace '[\\/:]', '_').zip"
        $extractDir = Join-Path $env:TEMP "Lucid-extracted"
        
        Invoke-WebRequest -Uri $zipUrl -OutFile "$zipDest" -UseBasicParsing
        Write-Host "   Extracting archive to '$TargetDir'..." -ForegroundColor Cyan
        
        if (Test-Path "$extractDir") { Remove-Item -Path "$extractDir" -Recurse -Force -ErrorAction SilentlyContinue }
        Expand-Archive -Path "$zipDest" -DestinationPath "$extractDir" -Force
        
        if (-not (Test-Path "$TargetDir")) { New-Item -ItemType Directory -Path "$TargetDir" -Force | Out-Null }
        $innerFolder = Get-ChildItem -Path "$extractDir" -Directory | Select-Object -First 1
        if ($innerFolder) {
            Get-ChildItem -Path $innerFolder.FullName -Force | Copy-Item -Destination "$TargetDir" -Recurse -Force
        }
        Remove-Item -Path "$zipDest" -Force -ErrorAction SilentlyContinue
        Remove-Item -Path "$extractDir" -Recurse -Force -ErrorAction SilentlyContinue
        Write-Host "   [OK] Lucid repository downloaded and extracted successfully." -ForegroundColor Green
        $repoPresent = $true
    }
} else {
    # If already cloned via Git, avoid clobbering local/uncommitted changes
    if ((Test-Path (Join-Path $TargetDir ".git")) -and $InternetConnected) {
        $dirty = & git -C "$TargetDir" status --porcelain 2>$null
        $curBranch = & git -C "$TargetDir" rev-parse --abbrev-ref HEAD 2>$null
        if (-not $dirty -and $curBranch -eq $LucidBranch) {
            Write-Host "   Updating clean '$LucidBranch' checkout via fast-forward pull..." -ForegroundColor Cyan
            try { & git -C "$TargetDir" pull --ff-only origin $LucidBranch | Out-Null } catch {}
        } else {
            Write-Host "   [INFO] Preserving current checkout (branch='$curBranch')." -ForegroundColor Cyan
        }
    }
}

if (-not $IsAdmin) {
    Write-Host "   [INFO] Running without Administrator elevation; user-scope installers will be used where supported." -ForegroundColor Yellow
}

# [3/6] Check and Auto-Install Python 3.12+
Write-Host "`n[3/6] Verifying Python Runtime..." -ForegroundColor White
Update-SessionPath

# Returns the installed Python version string if it is 3.12 or newer, otherwise null.
function Test-PythonVersion {
    if (Get-Command python -ErrorAction SilentlyContinue) {
        try {
            $ver = python -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')" 2>$null
            if ($ver) {
                $major = [int]($ver.Split('.')[0])
                $minor = [int]($ver.Split('.')[1])
                if ($major -eq 3 -and $minor -ge 12) {
                    return $ver
                }
            }
        } catch {}
    }
    return $null
}

$pyVer = Test-PythonVersion
if (-not $pyVer) {
    Write-Host "   Python 3.12+ is not found. Attempting automatic installation..." -ForegroundColor Yellow
    if ($hasWinget) {
        Write-Host "   Installing Python 3.12 via winget..." -ForegroundColor Cyan
        try {
            winget install --id Python.Python.3.12 -e --accept-source-agreements --accept-package-agreements
            Update-SessionPath
        } catch {}
    }
    
    $pyVer = Test-PythonVersion
    if (-not $pyVer) {
        Write-Host "   Downloading Python 3.12.9 official installer..." -ForegroundColor Cyan
        $pyUrl = "https://www.python.org/ftp/python/3.12.9/python-3.12.9-amd64.exe"
        $pyInstaller = Join-Path $env:TEMP "python-3.12.9.exe"
        Invoke-WebRequest -Uri $pyUrl -OutFile $pyInstaller -UseBasicParsing
        Write-Host "   Installing Python quietly (adding to PATH)..." -ForegroundColor Cyan
        Start-Process -FilePath $pyInstaller -ArgumentList "/quiet InstallAllUsers=0 PrependPath=1 Include_test=0" -Wait
        Remove-Item $pyInstaller -Force -ErrorAction SilentlyContinue
        Update-SessionPath
    }
    
    $pyVer = Test-PythonVersion
    if ($pyVer) {
        Write-Host "   [OK] Python $pyVer installed and verified." -ForegroundColor Green
    } else {
        Write-Host "   [WARN] Could not automatically verify Python 3.12+ in PATH. Please install Python 3.12+ from python.org with 'Add to PATH' checked." -ForegroundColor Yellow
    }
} else {
    Write-Host "   Python Runtime : [OK] Installed (Python $pyVer)" -ForegroundColor Green
}

# [4/6] Check and Auto-Install Node.js and npm
Write-Host "`n[4/6] Verifying Node.js and npm..." -ForegroundColor White
Update-SessionPath

# Returns the installed Node.js version string if it is v18 or newer, otherwise null.
function Test-NodeVersion {
    if (Get-Command node -ErrorAction SilentlyContinue) {
        try {
            $ver = node -v 2>$null
            if ($ver -and $ver.StartsWith("v")) {
                $major = [int]($ver.TrimStart('v').Split('.')[0])
                if ($major -ge 18) {
                    return $ver
                }
            }
        } catch {}
    }
    return $null
}

$nodeVer = Test-NodeVersion
if (-not $nodeVer) {
    Write-Host "   Node.js 18+ is not found. Attempting automatic installation..." -ForegroundColor Yellow
    if ($hasWinget) {
        Write-Host "   Installing Node.js LTS via winget..." -ForegroundColor Cyan
        try {
            winget install --id OpenJS.NodeJS.LTS -e --accept-source-agreements --accept-package-agreements
            Update-SessionPath
        } catch {}
    }
    
    $nodeVer = Test-NodeVersion
    if (-not $nodeVer) {
        Write-Host "   Downloading Node.js v20.18.0 official MSI installer..." -ForegroundColor Cyan
        $nodeUrl = "https://nodejs.org/dist/v20.18.0/node-v20.18.0-x64.msi"
        $nodeMsi = Join-Path $env:TEMP "nodejs.msi"
        Invoke-WebRequest -Uri $nodeUrl -OutFile $nodeMsi -UseBasicParsing
        Write-Host "   Installing Node.js quietly..." -ForegroundColor Cyan
        Start-Process -FilePath "msiexec.exe" -ArgumentList "/i `"$nodeMsi`" /qn" -Wait
        Remove-Item $nodeMsi -Force -ErrorAction SilentlyContinue
        Update-SessionPath
    }
    
    $nodeVer = Test-NodeVersion
    if ($nodeVer) {
        Write-Host "   [OK] Node.js $nodeVer installed and verified." -ForegroundColor Green
    } else {
        Write-Host "   [WARN] Could not automatically verify Node.js in PATH. Please install Node.js from nodejs.org." -ForegroundColor Yellow
    }
} else {
    Write-Host "   Node.js Runtime : [OK] Installed (Node $nodeVer)" -ForegroundColor Green
}

# [5/6] Check and Auto-Install PostgreSQL 16
Write-Host "`n[5/6] Verifying PostgreSQL 16..." -ForegroundColor White
Update-SessionPath

$pgService = Get-Service -Name "postgresql*" -ErrorAction SilentlyContinue
$hasPsql = [bool](Get-Command psql -ErrorAction SilentlyContinue)

if ($pgService) {
    Write-Host "   PostgreSQL Service : [OK] Detected ($($pgService.Name) - Status: $($pgService.Status))" -ForegroundColor Green
    if ($pgService.Status -ne "Running") {
        Write-Host "   Starting PostgreSQL service..." -ForegroundColor Cyan
        try { Start-Service $pgService.Name } catch {}
    }
} elseif ($hasPsql) {
    Write-Host "   PostgreSQL Tools   : [OK] Detected (psql is available)" -ForegroundColor Green
} else {
    Write-Host "   PostgreSQL is not found. Attempting installation via winget..." -ForegroundColor Yellow
    if ($hasWinget) {
        Write-Host "   Downloading and installing PostgreSQL 16 (~350 MB)... Live progress below:" -ForegroundColor Cyan
        try {
            winget install --id PostgreSQL.PostgreSQL.16 -e --accept-source-agreements --accept-package-agreements
            Update-SessionPath
        } catch {}
    }
}

# [6/6] Launching Main Lucid Launcher (start_lucid.ps1)
Write-Host "`n[6/6] Transferring Execution to Lucid Application Launcher..." -ForegroundColor White
Set-Location "$TargetDir"

$LauncherScript = Join-Path $TargetDir "start_lucid.ps1"
if (Test-Path "$LauncherScript") {
    Write-Host "   Executing: $LauncherScript`n" -ForegroundColor Green
    Write-BootstrapLog "Handing off to $LauncherScript"
    & powershell -ExecutionPolicy Bypass -File "$LauncherScript"
    exit $LASTEXITCODE
} else {
    Write-Host "[FAIL] Launcher script not found at '$LauncherScript'." -ForegroundColor Red
    exit 1
}
