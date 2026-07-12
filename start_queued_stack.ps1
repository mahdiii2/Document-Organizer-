param(
    [int]$Workers = 2
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$logs = Join-Path $root "service-logs"
New-Item -ItemType Directory -Force -Path $logs | Out-Null

$redisReady = python -c "from organizer_v2.infrastructure.job_queue import ping; print('ready' if ping() else 'down')" 2>$null
if ($redisReady -ne "ready") {
    docker compose -f (Join-Path $root "docker-compose.yml") up -d redis
}

Start-Process `
    -FilePath "python" `
    -ArgumentList "-m", "organizer_v2.api" `
    -WorkingDirectory $root `
    -WindowStyle Hidden `
    -RedirectStandardOutput (Join-Path $logs "fastapi.out.log") `
    -RedirectStandardError (Join-Path $logs "fastapi.err.log")

for ($index = 1; $index -le $Workers; $index++) {
    Start-Process `
        -FilePath "python" `
        -ArgumentList "-m", "organizer_v2.commands.worker", "--name", "worker-$index" `
        -WorkingDirectory $root `
        -WindowStyle Hidden `
        -RedirectStandardOutput (Join-Path $logs "worker-$index.out.log") `
        -RedirectStandardError (Join-Path $logs "worker-$index.err.log")
}

Write-Host "Redis, FastAPI, and $Workers workers started."
Write-Host "FastAPI docs: http://127.0.0.1:8000/docs"
