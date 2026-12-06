# Starts the local stack for hand testing: Postgres and Valkey in Docker, then api, worker,
# scheduler and web as hidden native processes. Guide: docs/how-to/test-locally.md
#
# Usage: powershell -ExecutionPolicy Bypass -File tools/dev-up.ps1 [-Lan] [-LanIp <ip>] [-FakeGoogle] [-AppUrl <url>]
#   -Lan         Bind web to 0.0.0.0 and set APP_URL to the LAN URL, for a phone on the same network.
#   -LanIp       Use this IPv4 address instead of the detected one. Implies -Lan.
#   -FakeGoogle  Start the e2e fake Google and point Google sign-in at it. Laptop only.
#   -AppUrl      Set APP_URL to an https tunnel URL and set Secure cookies.
#
# Never writes .env. Overrides go into the child processes' environment only.
# Logs and the PID file go to .dev/ (gitignored). Stop everything with tools/dev-down.ps1.
param(
    [switch]$Lan,
    [string]$LanIp,
    [switch]$FakeGoogle,
    [string]$AppUrl
)

$Root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$DevDir = Join-Path $Root ".dev"
$LogDir = Join-Path $DevDir "logs"
$PidFile = Join-Path $DevDir "pids.json"

function Stop-Up([string]$Message) {
    Write-Host $Message -ForegroundColor Red
    exit 1
}

function Show-Tail([string]$Path) {
    if (Test-Path $Path) {
        Write-Host "--- last lines of $Path"
        Get-Content $Path -Tail 20 | ForEach-Object { Write-Host $_ }
    }
}

# 1. Repo root and .env.
if (-not (Test-Path (Join-Path $Root ".env"))) {
    Stop-Up "No .env found. Copy .env.example to .env, then rerun."
}
if ($LanIp) { $Lan = $true }
if ($AppUrl -and -not $AppUrl.StartsWith("https://")) {
    Stop-Up "-AppUrl must start with https://, for example https://<name>.trycloudflare.com"
}

# 2. Docker.
cmd /c "docker info >nul 2>&1"
if ($LASTEXITCODE -ne 0) { Stop-Up "Start Docker Desktop, then rerun." }
$DockerBytes = [int64](docker info --format "{{.MemTotal}}")
$DockerGb = [math]::Round($DockerBytes / 1GB, 1)
if ($DockerBytes -gt 3.2GB) {
    Write-Host "Warning: Docker may use $DockerGb GB. CLAUDE.md caps it at 3 GB (.wslconfig)." -ForegroundColor Yellow
}

# 3. Ports. Checked before RAM, so a running stack gets this message.
$Ports = @(3000, 8000)
if ($FakeGoogle) { $Ports += 8091 }
foreach ($Port in $Ports) {
    $Conn = Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($Conn) {
        $Owner = (Get-Process -Id $Conn.OwningProcess -ErrorAction SilentlyContinue).ProcessName
        Stop-Up "Port $Port is in use by PID $($Conn.OwningProcess) ($Owner). Run tools/dev-down.ps1"
    }
}

# 4. RAM. Available memory counts the standby cache, so it is the number that matters.
try {
    $AvailMb = [int](Get-Counter '\Memory\Available MBytes' -ErrorAction Stop).CounterSamples[0].CookedValue
} catch {
    $AvailMb = [int]((Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory / 1024)
}
Write-Host "RAM available: $AvailMb MB. Largest processes:"
Get-Process | Sort-Object WorkingSet64 -Descending | Select-Object -First 5 |
    ForEach-Object { Write-Host ("  {0,-24} {1,6} MB" -f $_.ProcessName, [int]($_.WorkingSet64 / 1MB)) }
if ($AvailMb -lt 2000) {
    Stop-Up "Not started: under 2000 MB RAM available. The stack needs about 2.5 GB. Close apps, then rerun."
}
if ($AvailMb -lt 3000) {
    Write-Host "Warning: under 3000 MB RAM available. Close apps you do not need." -ForegroundColor Yellow
}

# 5. Desktop app. The CLI lives in ~\.local\bin and does not match these paths.
$Desktop = Get-Process claude -ErrorAction SilentlyContinue |
    Where-Object { $_.Path -like "*\WindowsApps\Claude_*" -or $_.Path -like "*\AnthropicClaude\*" }
if ($Desktop) {
    Write-Host "Warning: the Claude desktop app is running. Quit it before testing with Docker." -ForegroundColor Yellow
}

# LAN address: the private IPv4 on the interface that holds the default route.
if ($Lan -and -not $LanIp) {
    $Route = Get-NetRoute -DestinationPrefix "0.0.0.0/0" -ErrorAction SilentlyContinue |
        Sort-Object { $_.RouteMetric + $_.InterfaceMetric } | Select-Object -First 1
    if ($Route) {
        $LanIp = Get-NetIPAddress -AddressFamily IPv4 -InterfaceIndex $Route.InterfaceIndex -ErrorAction SilentlyContinue |
            Where-Object { $_.IPAddress -match '^(10\.|192\.168\.|172\.(1[6-9]|2[0-9]|3[01])\.)' } |
            Select-Object -First 1 -ExpandProperty IPAddress
    }
    if (-not $LanIp) { Stop-Up "No private LAN address found. Join a Wi-Fi network or pass -LanIp <ip>." }
}

New-Item -ItemType Directory -Force $LogDir | Out-Null
Push-Location $Root
try {
    # 6. Postgres and Valkey only. Named services, so the full profile never starts.
    Write-Host "Starting Postgres and Valkey..."
    cmd /c "docker compose up -d --wait postgres valkey > .dev\logs\compose.log 2>&1"
    if ($LASTEXITCODE -ne 0) { Show-Tail (Join-Path $LogDir "compose.log"); Stop-Up "docker compose failed." }

    # 7. Migrations.
    Write-Host "Migrating the database..."
    cmd /c "uv run alembic upgrade head > .dev\logs\alembic.log 2>&1"
    if ($LASTEXITCODE -ne 0) { Show-Tail (Join-Path $LogDir "alembic.log"); Stop-Up "Migration failed." }

    # 8. Stockfish files for the web app (the predev step of npm run dev).
    cmd /c "npm run engine:copy -w web > .dev\logs\engine-copy.log 2>&1"
    if ($LASTEXITCODE -ne 0) { Show-Tail (Join-Path $LogDir "engine-copy.log"); Stop-Up "Engine copy failed." }

    # 10. Child environment. pydantic-settings reads process env before .env.
    $Overrides = @{}
    if ($Lan) { $Overrides["APP_URL"] = "http://${LanIp}:3000" }
    if ($AppUrl) {
        $Overrides["APP_URL"] = $AppUrl.TrimEnd("/")
        $Overrides["COOKIE_SECURE"] = "true"
    }
    if ($FakeGoogle) {
        # The values web/e2e/fake-google.mjs expects (see web/playwright.config.ts).
        $Overrides["GOOGLE_CLIENT_ID"] = "premove-e2e-google"
        $Overrides["GOOGLE_CLIENT_SECRET"] = "premove-e2e-google-secret"
        $Overrides["GOOGLE_AUTH_URL"] = "http://127.0.0.1:8091/auth"
        $Overrides["GOOGLE_TOKEN_URL"] = "http://127.0.0.1:8091/token"
        $Overrides["GOOGLE_USERINFO_URL"] = "http://127.0.0.1:8091/userinfo"
    }
    # Start-Process copies this process's environment. Restore it afterwards,
    # so a run from an open shell leaves that shell unchanged.
    $Saved = @{}
    foreach ($Key in $Overrides.Keys) {
        $Saved[$Key] = [Environment]::GetEnvironmentVariable($Key, "Process")
        [Environment]::SetEnvironmentVariable($Key, $Overrides[$Key], "Process")
    }

    # 9. Native processes.
    $WebHost = if ($Lan) { "0.0.0.0" } else { "127.0.0.1" }
    $Specs = @(
        @{ Name = "api"; File = "uv"; Args = "run uvicorn premove.main:app --host 127.0.0.1 --port 8000"; Dir = $Root },
        @{ Name = "worker"; File = "uv"; Args = "run taskiq worker premove_workers.worker:broker --log-level INFO"; Dir = $Root },
        @{ Name = "scheduler"; File = "uv"; Args = "run taskiq scheduler premove_workers.worker:scheduler"; Dir = $Root },
        @{ Name = "web"; File = "npx.cmd"; Args = "--no-install next dev -H $WebHost"; Dir = (Join-Path $Root "web") }
    )
    if ($FakeGoogle) {
        $Specs += @{ Name = "fake-google"; File = "node"; Args = "web/e2e/fake-google.mjs"; Dir = $Root }
    }
    $Started = @()
    try {
        foreach ($Spec in $Specs) {
            $Proc = Start-Process -FilePath $Spec.File -ArgumentList $Spec.Args -WorkingDirectory $Spec.Dir `
                -WindowStyle Hidden -PassThru `
                -RedirectStandardOutput (Join-Path $LogDir "$($Spec.Name).log") `
                -RedirectStandardError (Join-Path $LogDir "$($Spec.Name).err.log")
            # 11. Write the PID file after each start, so dev-down can clean up a partial start.
            $Started += [pscustomobject]@{
                name = $Spec.Name; pid = $Proc.Id; process = $Proc.ProcessName; start = $Proc.StartTime.ToString("o")
            }
            ConvertTo-Json -InputObject @($Started) | Set-Content -Encoding utf8 $PidFile
            Write-Host "Started $($Spec.Name) (PID $($Proc.Id))."
        }
    } finally {
        foreach ($Key in $Saved.Keys) { [Environment]::SetEnvironmentVariable($Key, $Saved[$Key], "Process") }
    }

    # 12. Wait for web, API, Postgres and Valkey (one call through the web rewrite), then the landing page.
    Write-Host "Waiting for the app (the first compile can take a few minutes)..."
    $Deadline = (Get-Date).AddSeconds(180)
    $Ready = $false
    while ((Get-Date) -lt $Deadline) {
        $Dead = $Started | Where-Object { -not (Get-Process -Id $_.pid -ErrorAction SilentlyContinue) }
        if ($Dead) {
            foreach ($D in $Dead) { Show-Tail (Join-Path $LogDir "$($D.name).err.log") }
            Stop-Up "Stopped early: $(($Dead | ForEach-Object { $_.name }) -join ', '). Run tools/dev-down.ps1"
        }
        try {
            $Health = Invoke-WebRequest -UseBasicParsing -TimeoutSec 10 "http://127.0.0.1:3000/api/healthz"
            $Landing = Invoke-WebRequest -UseBasicParsing -TimeoutSec 60 "http://127.0.0.1:3000/"
            if ($Health.StatusCode -eq 200 -and $Landing.StatusCode -eq 200) { $Ready = $true; break }
        } catch { }
        Start-Sleep -Seconds 3
    }
    if (-not $Ready) {
        foreach ($S in $Started) { Show-Tail (Join-Path $LogDir "$($S.name).err.log") }
        Stop-Up "The app did not answer within 180 s. Read the logs in .dev\logs, then run tools/dev-down.ps1"
    }

    # 13. Summary.
    Write-Host ""
    Write-Host "Ready: http://127.0.0.1:3000" -ForegroundColor Green
    if ($Lan) { Write-Host "Phone: http://${LanIp}:3000 (open this URL on the laptop too)" -ForegroundColor Green }
    if ($AppUrl) { Write-Host "Tunnel: $AppUrl" -ForegroundColor Green }
    if ($FakeGoogle) { Write-Host "Google sign-in uses the fake Google on 127.0.0.1:8091." }
    Write-Host "Logs: $LogDir"
    Write-Host "Stop: powershell -ExecutionPolicy Bypass -File tools/dev-down.ps1"
} finally {
    Pop-Location
}
