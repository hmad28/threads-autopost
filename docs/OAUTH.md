# Meta Threads OAuth via Cloudflare Tunnel

Meta **does not accept** `localhost` / `127.0.0.1` redirect URLs. Use a public HTTPS tunnel.

## Quick setup

### 1. Start API (port 8787)
```powershell
cd apps\api
..\..\.venv\Scripts\Activate.ps1
uvicorn main:app --host 127.0.0.1 --port 8787 --reload
```

### 2. Start tunnel
```powershell
cd ..\..
.\scripts\tunnel.ps1
```

Copy the `https://xxxx.trycloudflare.com` URL.

### 3. Update `.env`
```
META_REDIRECT_URI=https://xxxx.trycloudflare.com/api/oauth/callback
MEDIA_PUBLIC_BASE_URL=https://xxxx.trycloudflare.com
API_URL=https://xxxx.trycloudflare.com
```

Restart API after editing `.env`.

### 4. Meta Developer Console

Open: **Use cases → Access the Threads API → Settings**

Fill **all 3 fields** (required to save):

| Field | Value |
|-------|-------|
| Redirect Callback URL | `https://xxxx.trycloudflare.com/api/oauth/callback` |
| Uninstall Callback URL | same |
| Delete Callback URL | same |

Direct link (replace APP_ID):
```
https://developers.facebook.com/apps/APP_ID/use_cases/customize/?use_case_enum=THREADS_API
```

### 5. Threads Tester

1. App Dashboard → App roles → Add **Threads Tester** (yourself)
2. Threads app → Settings → Account → Website permissions → **Accept invite**

### 6. Connect

1. Keep **tunnel + API running**
2. Dashboard → Accounts → Connect Account

Verify config: `https://xxxx.trycloudflare.com/api/oauth/config`

## Notes

- Quick tunnel URL **changes every restart** — update `.env` and Meta Console each time
- For stable URL, set up a [named Cloudflare tunnel](https://developers.cloudflare.com/cloudflare-one/connections/connect-apps)
- Same tunnel serves OAuth callback and media URLs for image posts
