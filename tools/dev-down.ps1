# Stops what tools/dev-up.ps1 started: the native processes, then the Postgres and Valkey containers.
# Guide: docs/how-to/test-locally.md
#
# Usage: powershell -ExecutionPolicy Bypass -File tools/dev-down.ps1
#
# Stops containers but never removes them or their volumes, so the database keeps its data.
# Kills a stray listener on 3000, 8000 or 8091 only when it is node or python.
# Keeps the logs in .dev/logs for reading. Never touches .env.

$Root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$PidFile = Join-Path $Root ".dev\pids.json"

# 1. Processes from the PID file. A matching start time proves the PID was not reused.
if (Test-Path $PidFile) {
    # PowerShell 5.1 emits a JSON array as one object. Assign first, then wrap, to get one entry per process.
    $Entries = Get-Content -Raw $PidFile | ConvertFrom-Json
    $Entries = @($Entries)
    foreach ($E in $Entries) {
        $Proc = Get-Process -Id $E.pid -ErrorAction SilentlyContinue
        if (-not $Proc) {
            Write-Host "$($E.name) (PID $($E.pid)) already stopped."
        } elseif ($Proc.StartTime.ToString("o") -ne $E.start) {
            Write-Host "$($E.name): PID $($E.pid) now belongs to another process. Left running."
        } else {
            # /T ends the whole tree, so node and python children of npx and uv stop too.
            cmd /c "taskkill /T /F /PID $($E.pid) >nul 2>&1"
            Write-Host "Stopped $($E.name) (PID $($E.pid))."
        }
    }
} else {
    Write-Host "No .dev\pids.json found. Checking ports only."
}

# 2. Stray listeners, for example a child that outlived its parent.
foreach ($Port in 3000, 8000, 8091) {
    $Conns = Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue
    foreach ($OwnerPid in @($Conns | Select-Object -ExpandProperty OwningProcess -Unique)) {
        $Owner = Get-Process -Id $OwnerPid -ErrorAction SilentlyContinue
        if (-not $Owner) { continue }
        if ($Owner.ProcessName -in @("node", "python")) {
            cmd /c "taskkill /T /F /PID $OwnerPid >nul 2>&1"
            Write-Host "Stopped $($Owner.ProcessName) on port $Port (PID $OwnerPid)."
        } else {
            Write-Host "Port $Port is held by $($Owner.ProcessName) (PID $OwnerPid). Left running." -ForegroundColor Yellow
        }
    }
}

# 3. Containers. Stop, not down: containers and volumes stay.
cmd /c "docker info >nul 2>&1"
if ($LASTEXITCODE -eq 0) {
    Push-Location $Root
    cmd /c "docker compose stop postgres valkey >nul 2>&1"
    $Code = $LASTEXITCODE
    Pop-Location
    if ($Code -eq 0) { Write-Host "Stopped Postgres and Valkey." }
    else { Write-Host "docker compose stop failed. Run it by hand: docker compose stop postgres valkey" -ForegroundColor Yellow }
} else {
    Write-Host "Docker is not running. No containers to stop."
}

# 4. PID file. Logs stay.
if (Test-Path $PidFile) { Remove-Item $PidFile }
Write-Host "Done. Logs stay in .dev\logs."
