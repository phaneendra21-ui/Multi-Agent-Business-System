param(
    [ValidateSet("start", "stop", "status")]
    [string]$Action = "start",
    [switch]$NoBrowser,
    [string]$RepoRoot = ""
)

$ErrorActionPreference = "Stop"

if (-not $RepoRoot) {
    $RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
}

$BackendDir = Join-Path $RepoRoot "backend"
$FrontendDir = Join-Path $RepoRoot "frontend"
$VenvPython = Join-Path $BackendDir ".venv\Scripts\python.exe"
$VenvUvicorn = Join-Path $BackendDir ".venv\Scripts\uvicorn.exe"
$RuntimeDir = Join-Path $PSScriptRoot "runtime"
$LogDir = Join-Path $RuntimeDir "logs"
$PidFile = Join-Path $RuntimeDir "pids.json"

$ApiHost = "127.0.0.1"
$ApiPort = 8000
$WebHost = "127.0.0.1"
$WebPort = 5173
$ApiHealthUrl = "http://${ApiHost}:${ApiPort}/api/health"
$WebUrl = "http://localhost:${WebPort}"
$WebProbeUrl = "http://${WebHost}:${WebPort}/"

$BackendLog = Join-Path $LogDir "backend.log"
$BackendErr = Join-Path $LogDir "backend.err.log"
$FrontendLog = Join-Path $LogDir "frontend.log"
$FrontendErr = Join-Path $LogDir "frontend.err.log"

New-Item -ItemType Directory -Force -Path $LogDir | Out-Null

function Read-PidState {
    if (-not (Test-Path $PidFile)) { return @{} }
    try {
        $obj = Get-Content $PidFile -Raw | ConvertFrom-Json
        $h = @{}
        foreach ($p in $obj.PSObject.Properties) { $h[$p.Name] = $p.Value }
        return $h
    } catch {
        return @{}
    }
}

function Save-PidState([hashtable]$State) {
    $State | ConvertTo-Json -Depth 4 | Set-Content -Path $PidFile -Encoding UTF8
}

function Get-TrackedProcess($Entry) {
    if (-not $Entry -or -not $Entry.pid) { return $null }
    try {
        $proc = Get-CimInstance Win32_Process -Filter "ProcessId = $([int]$Entry.pid)" -ErrorAction SilentlyContinue
        if (-not $proc) { return $null }
        if ($Entry.created -and $proc.CreationDate -and ([string]$proc.CreationDate -ne [string]$Entry.created)) {
            return $null # PID was reused by an unrelated process
        }
        return $proc
    } catch {
        return $null
    }
}

function Test-TcpPort([string]$HostName, [int]$Port) {
    try {
        $client = New-Object System.Net.Sockets.TcpClient
        $ar = $client.BeginConnect($HostName, $Port, $null, $null)
        $ok = $ar.AsyncWaitHandle.WaitOne(350, $false)
        if ($ok -and $client.Connected) {
            $client.EndConnect($ar)
            $client.Close()
            return $true
        }
        $client.Close()
        return $false
    } catch {
        return $false
    }
}

function Probe-Http([string]$Url) {
    try {
        $resp = Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 3 -ErrorAction Stop
        return @{ ok = ($resp.StatusCode -ge 200 -and $resp.StatusCode -lt 400); status = $resp.StatusCode; body = $resp.Content }
    } catch {
        return @{ ok = $false; status = 0; body = "" }
    }
}

function Wait-ForUrl([string]$Url, [string]$Label, [int]$TimeoutSec = 40) {
    $deadline = (Get-Date).AddSeconds($TimeoutSec)
    while ((Get-Date) -lt $deadline) {
        $r = Probe-Http $Url
        if ($r.ok) { return $r }
        Start-Sleep -Milliseconds 500
    }
    return @{ ok = $false; status = 0; body = "" }
}

function Stop-TrackedService([string]$Name, $Entry) {
    $proc = Get-TrackedProcess $Entry
    if (-not $proc) {
        return "not running (or PID already exited)"
    }
    try {
        $out = & taskkill.exe /PID ([int]$Entry.pid) /T /F 2>&1
        Start-Sleep -Milliseconds 400
        if (-not (Get-TrackedProcess $Entry)) {
            return "stopped (PID $($Entry.pid))"
        }
        return "failed to stop PID $($Entry.pid): $out"
    } catch {
        return "error stopping PID $($Entry.pid): $($_.Exception.Message)"
    }
}

if ($Action -eq "status") {
    $state = Read-PidState
    $bProc = Get-TrackedProcess $state["backend"]
    $fProc = Get-TrackedProcess $state["frontend"]
    $health = Probe-Http $ApiHealthUrl
    $web = Probe-Http $WebProbeUrl

    Write-Host "========================================"
    Write-Host "           STRATWISE STATUS             "
    Write-Host "========================================"
    Write-Host ("Backend  (tracked PID) : " + $(if ($bProc) { "RUNNING (PID $($bProc.ProcessId))" } else { "NOT TRACKED / STOPPED" }))
    Write-Host ("Backend  (port $ApiPort)  : " + $(if ($health.ok) { "HEALTHY (HTTP $($health.status))" } elseif (Test-TcpPort $ApiHost $ApiPort) { "PORT IN USE (UNHEALTHY)" } else { "DOWN" }))
    if ($health.ok) { Write-Host ("Health JSON            : " + $health.body) }
    Write-Host ("Frontend (tracked PID) : " + $(if ($fProc) { "RUNNING (PID $($fProc.ProcessId))" } else { "NOT TRACKED / STOPPED" }))
    Write-Host ("Frontend (port $WebPort)  : " + $(if ($web.ok) { "REACHABLE (HTTP $($web.status))" } elseif (Test-TcpPort $WebHost $WebPort) { "PORT IN USE (NOT READY)" } else { "DOWN" }))
    Write-Host "----------------------------------------"
    Write-Host "Frontend URL : $WebUrl"
    Write-Host "Backend URL  : http://${ApiHost}:${ApiPort}"
    Write-Host "Health URL   : $ApiHealthUrl"
    Write-Host "Backend Log  : $BackendLog"
    Write-Host "Backend Err  : $BackendErr"
    Write-Host "Frontend Log : $FrontendLog"
    Write-Host "Frontend Err : $FrontendErr"
    Write-Host "========================================"
    exit 0
}

if ($Action -eq "stop") {
    Write-Host "Stopping Stratwise launcher-managed services..."
    $state = Read-PidState
    if ($state.Count -eq 0) {
        Write-Host "No launcher-tracked processes found in $PidFile."
        exit 0
    }
    $bMsg = Stop-TrackedService "backend" $state["backend"]
    $fMsg = Stop-TrackedService "frontend" $state["frontend"]
    Write-Host "Backend  : $bMsg"
    Write-Host "Frontend : $fMsg"
    Remove-Item -Path $PidFile -Force -ErrorAction SilentlyContinue
    Write-Host "PID tracking cleaned up. Unrelated Python/Node processes were NOT touched."
    exit 0
}

# -------- START ACTION --------
Write-Host "Starting Stratwise from: $RepoRoot"

if (-not (Test-Path $BackendDir)) { Write-Host "[ERROR] Missing backend directory: $BackendDir"; exit 1 }
if (-not (Test-Path $FrontendDir)) { Write-Host "[ERROR] Missing frontend directory: $FrontendDir"; exit 1 }
if (-not (Test-Path $VenvPython)) { Write-Host "[ERROR] Missing Python virtual environment: $VenvPython"; exit 1 }
if (-not (Get-Command node -ErrorAction SilentlyContinue)) { Write-Host "[ERROR] Node.js is not installed or not in PATH."; exit 1 }
$viteBin = Join-Path $FrontendDir "node_modules\vite\bin\vite.js"
if (-not (Test-Path $viteBin)) { Write-Host "[ERROR] Frontend dependencies missing ($viteBin). Run 'npm install' inside frontend."; exit 1 }

$state = Read-PidState
$startedAny = $false

# Backend check / launch
$bProc = Get-TrackedProcess $state["backend"]
$healthNow = Probe-Http $ApiHealthUrl
if ($bProc -and $healthNow.ok) {
    Write-Host "[OK] Backend already running (PID $($bProc.ProcessId)). Skipping duplicate start."
} elseif ($healthNow.ok) {
    Write-Host "[OK] Backend already responding on $ApiHealthUrl (externally started). Skipping duplicate start."
} elseif (Test-TcpPort $ApiHost $ApiPort) {
    Write-Host "[ERROR] Port $ApiPort is already used by another process that is NOT responding as Stratwise /api/health."
    Write-Host "        Stop that process or free port $ApiPort and try again."
    exit 1
} else {
    Write-Host "Starting FastAPI backend on http://${ApiHost}:${ApiPort} ..."
    $bExe = if (Test-Path $VenvUvicorn) { $VenvUvicorn } else { $VenvPython }
    $bArgs = if (Test-Path $VenvUvicorn) {
        @("app.main:app", "--host", $ApiHost, "--port", "$ApiPort")
    } else {
        @("-m", "uvicorn", "app.main:app", "--host", $ApiHost, "--port", "$ApiPort")
    }
    $bp = Start-Process -FilePath $bExe -ArgumentList $bArgs -WorkingDirectory $BackendDir `
        -RedirectStandardOutput $BackendLog -RedirectStandardError $BackendErr `
        -WindowStyle Hidden -PassThru
    Start-Sleep -Milliseconds 300
    $bCim = Get-CimInstance Win32_Process -Filter "ProcessId = $($bp.Id)" -ErrorAction SilentlyContinue
    $state["backend"] = @{ pid = $bp.Id; created = $(if ($bCim) { [string]$bCim.CreationDate } else { "" }); started_at = (Get-Date).ToString("o") }
    Save-PidState $state
    $startedAny = $true
}

# Frontend check / launch
$fProc = Get-TrackedProcess $state["frontend"]
$webNow = Probe-Http $WebProbeUrl
if ($fProc -and $webNow.ok) {
    Write-Host "[OK] Frontend already running (PID $($fProc.ProcessId)). Skipping duplicate start."
} elseif ($webNow.ok) {
    Write-Host "[OK] Frontend already responding on $WebUrl (externally started). Skipping duplicate start."
} elseif (Test-TcpPort $WebHost $WebPort) {
    Write-Host "[ERROR] Port $WebPort is already used by another process that is NOT responding as Stratwise."
    exit 1
} else {
    Write-Host "Starting React/Vite frontend on $WebUrl ..."
    $nodeExe = (Get-Command node).Source
    $fp = Start-Process -FilePath $nodeExe -ArgumentList @($viteBin, "--host", $WebHost, "--port", "$WebPort", "--strictPort") `
        -WorkingDirectory $FrontendDir `
        -RedirectStandardOutput $FrontendLog -RedirectStandardError $FrontendErr `
        -WindowStyle Hidden -PassThru
    Start-Sleep -Milliseconds 300
    $fCim = Get-CimInstance Win32_Process -Filter "ProcessId = $($fp.Id)" -ErrorAction SilentlyContinue
    $state["frontend"] = @{ pid = $fp.Id; created = $(if ($fCim) { [string]$fCim.CreationDate } else { "" }); started_at = (Get-Date).ToString("o") }
    Save-PidState $state
    $startedAny = $true
}

Write-Host "Waiting for services to become healthy..."
$bReady = Wait-ForUrl $ApiHealthUrl "Backend" 45
if (-not $bReady.ok) {
    Write-Host "[ERROR] Backend failed health check at $ApiHealthUrl."
    Write-Host "        Check log: $BackendErr"
    if (Test-Path $BackendErr) { Get-Content $BackendErr -Tail 15 }
    exit 1
}
$fReady = Wait-ForUrl $WebProbeUrl "Frontend" 45
if (-not $fReady.ok) {
    Write-Host "[ERROR] Frontend failed to respond at $WebProbeUrl."
    Write-Host "        Check log: $FrontendErr"
    if (Test-Path $FrontendErr) { Get-Content $FrontendErr -Tail 15 }
    exit 1
}

Write-Host ""
Write-Host "========================================"
Write-Host "     STRATWISE IS READY TO USE          "
Write-Host "========================================"
Write-Host "Frontend : $WebUrl"
Write-Host "Backend  : http://${ApiHost}:${ApiPort}"
Write-Host "Health   : $($bReady.body)"
Write-Host "Logs     : $LogDir"
Write-Host "Stop     : Double-click Stop_Stratwise.bat"
Write-Host "========================================"

if (-not $NoBrowser) {
    Start-Process $WebUrl
}
exit 0
