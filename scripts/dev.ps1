param(
    [Parameter(Position=0)]
    [ValidateSet("api", "worker", "beat", "web", "redis")]
    [string]$Target = "api"
)

$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot
$ApiPort = if ($env:API_PORT) { $env:API_PORT } else { "8787" }

switch ($Target) {
    "api" {
        Set-Location "$ProjectRoot\apps\api"
        uvicorn main:app --reload --host 127.0.0.1 --port $ApiPort
    }
    "worker" {
        Set-Location "$ProjectRoot\apps\worker"
        celery -A celery_app worker --loglevel=info -P solo
    }
    "beat" {
        Set-Location "$ProjectRoot\apps\worker"
        celery -A celery_app beat --loglevel=info
    }
    "web" {
        Set-Location "$ProjectRoot\apps\web"
        npm run dev
    }
    "redis" {
        Set-Location $ProjectRoot
        docker compose up -d
    }
}
