# Threads Autopost

Threads Autopost is a local-first dashboard for finding AI and developer topics, generating Threads post drafts with a local OpenAI-compatible model, then scheduling or publishing those posts to one or more Threads accounts.

The project is designed for a personal/local workflow: FastAPI handles the API and OAuth, Celery handles background jobs, SQLite stores local data, Redis backs the queue, and Next.js provides the dashboard.

## Features

- Discover topic ideas from curated RSS and social/news sources.
- Rank fresh topics with a local AI model.
- Generate multiple post variants in Indonesian or a custom account persona.
- Connect Threads accounts through OAuth or an access token.
- Upload media, expose local media through a public tunnel, and publish image/carousel posts.
- Schedule posts and publish due items through Celery Beat.
- Track Threads publishing quota and token refresh status.

## Project Layout

```text
apps/
  api/        FastAPI app, API routers, OAuth, Alembic config
  web/        Next.js dashboard
  worker/     Celery worker, beat schedule, background tasks
packages/
  core/       Shared config, database models, schemas, services
docs/         OAuth and tunnel setup notes
scripts/      PowerShell helpers for local development
```

## Tech Stack

- Python 3.11+
- FastAPI, SQLAlchemy async, SQLite, Alembic
- Celery with Redis
- Next.js 16, React 19, TypeScript, Tailwind CSS
- OpenAI-compatible local AI endpoint such as Ollama, LM Studio, or vLLM
- Meta Threads API

## Prerequisites

- Python 3.11 or newer
- Node.js 18 or newer
- Docker Desktop, or another local Redis install
- A Meta Developer app with Threads API access
- A local OpenAI-compatible AI server
- Cloudflare Tunnel or ngrok for OAuth callbacks and media publishing

## Setup

Clone the repository, then create the root environment file:

```powershell
Copy-Item .env.example .env
```

Generate strong local secrets and put them into `.env`:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

Set at least these values in `.env`:

```env
APP_SECRET_KEY=replace-with-random-secret
ENCRYPTION_KEY=replace-with-random-secret
WEB_URL=http://localhost:3000
API_URL=http://localhost:8787
META_APP_ID=
META_APP_SECRET=
THREADS_APP_ID=
THREADS_APP_SECRET=
META_REDIRECT_URI=https://your-tunnel.trycloudflare.com/api/oauth/callback
AI_BASE_URL=http://localhost:11434/v1
AI_API_KEY=ollama
AI_MODEL=llama3.2
MEDIA_PUBLIC_BASE_URL=https://your-tunnel.trycloudflare.com
```

Install Python dependencies:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Install web dependencies:

```powershell
cd apps\web
Copy-Item .env.local.example .env.local
npm install
cd ..\..
```

## Running Locally

Run each long-lived process in its own terminal.

Start Redis:

```powershell
docker compose up -d redis
```

Start the API on `http://localhost:8787`:

```powershell
.\.venv\Scripts\Activate.ps1
cd apps\api
uvicorn main:app --reload --host 127.0.0.1 --port 8787
```

Start the Celery worker:

```powershell
.\.venv\Scripts\Activate.ps1
cd apps\worker
celery -A celery_app worker --loglevel=info -P solo
```

Start Celery Beat:

```powershell
.\.venv\Scripts\Activate.ps1
cd apps\worker
celery -A celery_app beat --loglevel=info
```

Start the web dashboard:

```powershell
cd apps\web
npm run dev
```

Open:

- Web dashboard: `http://localhost:3000`
- API health: `http://localhost:8787/api/health`
- API docs: `http://localhost:8787/docs`

### PowerShell Helper

You can also use the helper script from the project root:

```powershell
.\scripts\dev.ps1 redis
.\scripts\dev.ps1 api
.\scripts\dev.ps1 worker
.\scripts\dev.ps1 beat
.\scripts\dev.ps1 web
```

Use a separate terminal per target.

## OAuth and Media Tunnel

Threads OAuth callbacks and media URLs need a public HTTPS URL. For local development, start the API on port `8787`, then expose it:

```powershell
cloudflared tunnel --url http://localhost:8787
```

Copy the generated `https://*.trycloudflare.com` URL and update:

- `.env`: `META_REDIRECT_URI`, `MEDIA_PUBLIC_BASE_URL`, and usually `API_URL`
- Meta Developer Console: Threads redirect callback URL, uninstall callback URL, and delete callback URL
- Dashboard Settings: Media Public Base URL

Media is served through the API at:

```text
https://your-tunnel.trycloudflare.com/api/media/{media_id}
```

See [docs/OAUTH.md](docs/OAUTH.md) and [docs/TUNNEL.md](docs/TUNNEL.md) for the detailed Meta and tunnel checklist.

## Dashboard Workflow

1. Open **Settings** and confirm the local AI model plus media tunnel URL.
2. Open **Accounts** and connect a Threads account.
3. Open **Topics**, scrape sources, then run AI ranking.
4. Open **Studio** from a selected topic, generate variants, edit the draft, and optionally attach media.
5. Publish immediately or schedule the draft.
6. Open **Queue** to monitor scheduled posts.

## Useful API Endpoints

- `GET /api/health` - health check
- `GET /api/topics` - list topic inbox items
- `POST /api/topics/scrape` - scrape configured sources
- `POST /api/topics/rank` - rank new topics with AI
- `POST /api/drafts/generate` - generate post variants
- `POST /api/drafts/publish-now` - publish a draft immediately
- `GET /api/schedule` - list scheduled posts
- `POST /api/media/upload` - upload media for a draft

## Development Notes

- The local database and uploaded media live under `data/`, which is ignored by git.
- `.env`, `.env.local`, `.venv`, `node_modules`, and build outputs are ignored by git.
- On Windows, Celery should be started with `-P solo`.
- If Redis or Celery is unavailable, some API-triggered jobs fall back to inline execution, but scheduled publishing still needs Celery Beat.
- The default frontend API URL is `http://localhost:8787`; keep `apps/web/.env.local` in sync if you change the API port.

## Troubleshooting

If the dashboard shows API errors, confirm the API is running and `apps/web/.env.local` contains:

```env
NEXT_PUBLIC_API_URL=http://localhost:8787
```

If image or carousel publishing fails, confirm `MEDIA_PUBLIC_BASE_URL` is set to a public HTTPS tunnel and that the uploaded media URL opens in an incognito browser.

If OAuth fails with a redirect mismatch, update the current tunnel URL in both `.env` and the Meta Developer Console, then restart the API.

## License

No license file is currently included. Add a `LICENSE` file before distributing or accepting external contributions.
