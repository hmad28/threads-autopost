# Start Cloudflare quick tunnel for OAuth + media
# URL changes every restart — update .env META_REDIRECT_URI + Meta Console after restart

$Cloudflared = "C:\Program Files (x86)\cloudflared\cloudflared.exe"
$ApiPort = if ($env:API_PORT) { $env:API_PORT } else { 8787 }

if (-not (Test-Path $Cloudflared)) {
    Write-Host "cloudflared not found. Install: winget install Cloudflare.cloudflared"
    exit 1
}

Write-Host "Starting tunnel -> http://127.0.0.1:$ApiPort"
Write-Host "Copy the https://*.trycloudflare.com URL and update:"
Write-Host "  1. .env -> META_REDIRECT_URI, MEDIA_PUBLIC_BASE_URL, API_URL"
Write-Host "  2. Meta Developer Console -> all 3 Threads callback URLs"
Write-Host ""

& $Cloudflared tunnel --url "http://127.0.0.1:$ApiPort"
