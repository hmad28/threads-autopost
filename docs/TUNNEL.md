# Tunnel setup for media publishing

Threads API requires **publicly accessible URLs** for images and videos. When running locally, use a tunnel to expose the FastAPI server.

## Cloudflare Tunnel (recommended)

1. Install [cloudflared](https://developers.cloudflare.com/cloudflare-one/connections/connect-apps/install-and-setup/installation/)
2. Start the API on port 8787
3. Run:

```powershell
cloudflared tunnel --url http://localhost:8787
```

4. Copy the `https://*.trycloudflare.com` URL
5. Paste it in **Settings → Media Public Base URL** (no trailing slash)

Media will be available at:

```
{your-tunnel}/api/media/{media_id}
```

## ngrok

```powershell
ngrok http 8787
```

Use the HTTPS forwarding URL the same way.

## Verify

After uploading an image in Studio, open the public URL in a browser (incognito). If it loads, Threads can fetch it for publishing.

## Notes

- Keep the tunnel running while publishing media posts
- The tunnel URL changes each session unless you configure a named Cloudflare tunnel
- Text-only posts do not require a tunnel
