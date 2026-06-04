import hashlib

import hmac

import secrets

import time



import httpx

from fastapi import APIRouter, Depends, HTTPException, Query

from fastapi.responses import HTMLResponse, RedirectResponse

from sqlalchemy.ext.asyncio import AsyncSession



from threads_core.config import get_settings

from threads_core.database import get_db

from threads_core.schemas import AccountOut, ExchangeCodeBody

from threads_core.services.threads import ThreadsAPIError, ThreadsOAuthService



from .oauth_helpers import save_account_from_token



router = APIRouter()





def _state_secret() -> str:

    settings = get_settings()

    return settings.threads_app_secret or settings.meta_app_secret or settings.app_secret_key





def _make_state() -> str:

    ts = str(int(time.time()))

    nonce = secrets.token_urlsafe(8)

    payload = f"{ts}.{nonce}"

    sig = hmac.new(_state_secret().encode(), payload.encode(), hashlib.sha256).hexdigest()[:32]

    return f"{payload}.{sig}"





def _verify_state(state: str) -> bool:

    try:

        ts, nonce, sig = state.rsplit(".", 2)

        payload = f"{ts}.{nonce}"

        expected = hmac.new(_state_secret().encode(), payload.encode(), hashlib.sha256).hexdigest()[:32]

        if not hmac.compare_digest(sig, expected):

            return False

        return (time.time() - int(ts)) <= 3600

    except Exception:

        return False





def _redirect_variants(settings) -> dict[str, str]:

    plain = settings.meta_redirect_uri.rstrip("/")

    slash = plain + "/"

    return {"plain": plain, "slash": slash}





@router.get("/config")

async def oauth_config():

    settings = get_settings()

    service = ThreadsOAuthService()

    client_id = service.client_id

    using_threads_id = bool(settings.threads_app_id)

    variants = _redirect_variants(settings)

    meta_app = settings.meta_app_id or client_id

    return {

        "redirect_uri": settings.meta_redirect_uri,

        "redirect_uri_plain": variants["plain"],

        "redirect_uri_with_trailing_slash": variants["slash"],

        "redirect_uri_mismatch_hint": (

            "Meta often saves callback URLs WITH trailing slash. "

            "If OAuth fails, set META_REDIRECT_URI to match Meta exactly, restart API, retry."

        ),

        "client_id_used": client_id,

        "using_dedicated_threads_app_id": using_threads_id,

        "scopes": settings.threads_scopes,

        "scopes_list": [s.strip() for s in settings.threads_scopes.split(",") if s.strip()],

        "has_keyword_search_scope": "threads_keyword_search" in settings.threads_scopes,

        "login_url_with_search": (
            f"{settings.api_url}/api/oauth/login"
            f"?scope=threads_basic,threads_content_publish,threads_keyword_search"
        ),

        "login_url": f"{settings.api_url}/api/oauth/login",

        "login_url_plain_redirect": f"{settings.api_url}/api/oauth/login?redirect_style=plain",

        "login_url_slash_redirect": f"{settings.api_url}/api/oauth/login?redirect_style=slash",

        "login_url_basic_only": f"{settings.api_url}/api/oauth/login?scope=threads_basic",

        "authorize_url_preview": service.get_authorization_url("preview", redirect_uri=variants["plain"]),

        "authorize_url_preview_slash": service.get_authorization_url("preview", redirect_uri=variants["slash"]),

        "setup_page": f"{settings.api_url}/api/oauth/setup",

        "meta_console": {

            "threads_settings": f"https://developers.facebook.com/apps/{meta_app}/use_cases/customize/?use_case_enum=THREADS_API",

            "app_roles": f"https://developers.facebook.com/apps/{meta_app}/roles/roles/",

            "basic_settings": f"https://developers.facebook.com/apps/{meta_app}/settings/basic/",

            "access_token_tool": f"https://developers.facebook.com/tools/accesstoken/?app_id={meta_app}",

        },

        "threads_invite_links": {

            "website_permissions": "https://www.threads.com/settings/account/website_permissions",

            "mobile_note": "Or Threads app → Settings → Account → Website permissions → Invites",

        },

        "checklist": [

            "Use Threads App ID & Secret from App settings > Basic (NOT the main App ID at top)",

            "Redirect URI in Meta must EXACTLY match what we send (try plain vs slash links below)",

            "Add yourself as Threads Tester: App roles → Threads Tester (not just Developer)",

            "Accept invite at threads.com/settings/account/website_permissions OR in mobile app",

            "Finish customization: Use cases → Access Threads API → complete setup wizard",

            "Login with the SAME Threads account you added as Tester",

            "Keep Cloudflare tunnel running during OAuth",

            "Meta Console → Threads API → Permissions → enable threads_keyword_search (Keyword Search)",

            "Reconnect after enabling search scope (disconnect account, Connect again)",

        ],

    }





@router.get("/setup", response_class=HTMLResponse)

async def oauth_setup_page():

    settings = get_settings()

    service = ThreadsOAuthService()

    variants = _redirect_variants(settings)

    meta_app = settings.meta_app_id or service.client_id

    plain_url = service.get_authorization_url("setup", redirect_uri=variants["plain"], scopes="threads_basic")

    slash_url = service.get_authorization_url("setup", redirect_uri=variants["slash"], scopes="threads_basic")

    return f"""<!doctype html>

<html lang="en"><head><meta charset="utf-8"><title>Threads OAuth Setup</title>

<style>body{{font:14px/1.5 system-ui;max-width:760px;margin:2rem auto;padding:0 1rem;color:#111}}

code,pre{{background:#f4f4f5;padding:.2rem .4rem;border-radius:4px;word-break:break-all}}

.box{{border:1px solid #ddd;border-radius:8px;padding:1rem;margin:1rem 0}}

a.btn{{display:inline-block;margin:.25rem .5rem .25rem 0;padding:.5rem .75rem;background:#111;color:#fff;text-decoration:none;border-radius:6px}}

.warn{{background:#fff7ed;border-color:#fdba74}}</style></head><body>

<h1>Threads OAuth Setup</h1>

<p>Server-side checks are OK. If Meta still shows <strong>Something went wrong</strong>, fix Meta-side config below.</p>

<div class="box warn"><strong>Redirect URI must match EXACTLY.</strong> Register one of these in Meta Console (all 3 callback fields), then click the matching button:

<pre>{variants["plain"]}</pre>

<pre>{variants["slash"]}</pre>

</div>

<p><a class="btn" href="{plain_url}">Try OAuth (no trailing slash)</a>

<a class="btn" href="{slash_url}">Try OAuth (with trailing slash)</a></p>

<div class="box"><strong>Threads Tester invite</strong>

<ol>

<li><a href="https://developers.facebook.com/apps/{meta_app}/roles/roles/">Add Threads Tester</a> (your Threads username)</li>

<li><a href="https://www.threads.com/settings/account/website_permissions">Accept invite on threads.com</a> (same account)</li>

<li>Retry OAuth with the same account</li>

</ol></div>

<p><a href="{settings.api_url}/api/oauth/diagnose">JSON diagnose</a> ·

<a href="{settings.web_url}/accounts">Back to dashboard</a></p>

</body></html>"""





@router.get("/diagnose")

async def oauth_diagnose():

    settings = get_settings()

    service = ThreadsOAuthService()

    client_id = service.client_id

    client_secret = service.client_secret

    variants = _redirect_variants(settings)



    credentials_ok = False

    credential_error = ""

    if client_id and client_secret:

        try:

            async with httpx.AsyncClient(timeout=15.0) as client:

                resp = await client.get(

                    "https://graph.threads.net/oauth/access_token",

                    params={

                        "client_id": client_id,

                        "client_secret": client_secret,

                        "grant_type": "client_credentials",

                    },

                )

                credentials_ok = resp.status_code < 400 and "access_token" in resp.json()

                if not credentials_ok:

                    credential_error = resp.text[:200]

        except Exception as exc:

            credential_error = str(exc)[:200]



    tunnel_ok = False

    tunnel_error = ""

    try:

        async with httpx.AsyncClient(timeout=10.0) as client:

            resp = await client.get(f"{settings.api_url.rstrip('/')}/api/health")

            tunnel_ok = resp.status_code < 400

    except Exception as exc:

        tunnel_error = str(exc)[:200]



    callback_ok = False

    callback_error = ""

    try:

        async with httpx.AsyncClient(timeout=10.0, follow_redirects=False) as client:

            resp = await client.get(f"{settings.api_url.rstrip('/')}/api/oauth/callback")

            callback_ok = resp.status_code in (307, 302, 200)

    except Exception as exc:

        callback_error = str(exc)[:200]



    using_threads_id = bool(settings.threads_app_id)

    likely_blockers: list[str] = []

    if not credentials_ok:

        likely_blockers.append("THREADS_APP_ID / THREADS_APP_SECRET invalid or wrong pair")

    if not using_threads_id:

        likely_blockers.append("THREADS_APP_ID not set — still using main Meta App ID")

    if not tunnel_ok:

        likely_blockers.append("Cloudflare tunnel down or API_URL mismatch")

    if credentials_ok and tunnel_ok:

        likely_blockers.extend(

            [

                "Redirect URI mismatch — compare Meta saved value with redirect_uri_plain vs redirect_uri_with_trailing_slash",

                "Threads Tester invite not accepted at threads.com/settings/account/website_permissions",

                "Added as Developer/Admin but NOT as Threads Tester specifically",

                "Threads API use-case customization not finished in Meta Console",

                "Logging in with a different Threads account than the Tester account",

            ]

        )



    return {

        "server_side_ok": credentials_ok and tunnel_ok and callback_ok,

        "credentials_valid": credentials_ok,

        "credential_error": credential_error or None,

        "tunnel_reachable": tunnel_ok,

        "tunnel_error": tunnel_error or None,

        "callback_reachable": callback_ok,

        "callback_error": callback_error or None,

        "using_dedicated_threads_app_id": using_threads_id,

        "client_id_used": client_id,

        "redirect_uri_loaded": settings.meta_redirect_uri,

        "redirect_uri_plain": variants["plain"],

        "redirect_uri_with_trailing_slash": variants["slash"],

        "likely_blockers": likely_blockers,

        "setup_page": f"{settings.api_url}/api/oauth/setup",

        "next_steps": [

            "Open setup_page and try BOTH redirect variants (plain vs slash)",

            "Accept tester invite at https://www.threads.com/settings/account/website_permissions",

            "If OAuth still fails, use dashboard 'Connect with token' workaround",

        ],

    }





@router.get("/login")

async def oauth_login(

    scope: str | None = Query(None),

    redirect_style: str | None = Query(None),

):

    settings = get_settings()

    service = ThreadsOAuthService()

    if not service.client_id or not service.client_secret:

        raise HTTPException(

            status_code=400,

            detail="Configure THREADS_APP_ID and THREADS_APP_SECRET (or META_APP_ID/SECRET) in .env",

        )

    state = _make_state()

    scopes = scope if scope else settings.threads_scopes

    redirect_uri = ThreadsOAuthService.resolve_redirect_uri(redirect_style)

    url = service.get_authorization_url(state, scopes=scopes, redirect_uri=redirect_uri)

    return RedirectResponse(url)





@router.post("/exchange-code", response_model=AccountOut)

async def oauth_exchange_code(body: ExchangeCodeBody, db: AsyncSession = Depends(get_db)):

    oauth_service = ThreadsOAuthService()

    redirect_uri = body.redirect_uri or oauth_service.settings.meta_redirect_uri

    try:

        token_data = await oauth_service.exchange_code(body.code, redirect_uri=redirect_uri)

    except (ThreadsAPIError, Exception) as exc:

        raise HTTPException(status_code=400, detail=str(exc)) from exc



    try:

        account = await save_account_from_token(

            db,

            token_data["access_token"],

            threads_user_id=token_data["user_id"],

        )

    except ValueError as exc:

        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return account





@router.get("/callback")

async def oauth_callback(

    code: str | None = Query(None),

    state: str | None = Query(None),

    error: str | None = Query(None),

    error_description: str | None = Query(None),

    redirect_style: str | None = Query(None),

    db: AsyncSession = Depends(get_db),

):

    settings = get_settings()

    web = settings.web_url.rstrip("/")



    if error:

        msg = error_description or error

        return RedirectResponse(f"{web}/accounts?oauth_error={error}&detail={msg}")



    if not code or not state:

        return RedirectResponse(f"{web}/accounts?oauth_error=missing_params")



    if not _verify_state(state):

        return RedirectResponse(f"{web}/accounts?oauth_error=invalid_state")



    oauth_service = ThreadsOAuthService()

    redirect_uri = ThreadsOAuthService.resolve_redirect_uri(redirect_style)

    try:

        token_data = await oauth_service.exchange_code(code, redirect_uri=redirect_uri)

    except (ThreadsAPIError, Exception) as exc:

        return RedirectResponse(f"{web}/accounts?oauth_error=token_exchange&detail={str(exc)[:200]}")



    try:

        await save_account_from_token(

            db,

            token_data["access_token"],

            threads_user_id=token_data["user_id"],

        )

    except ValueError as exc:

        return RedirectResponse(f"{web}/accounts?oauth_error=profile&detail={str(exc)[:200]}")



    return RedirectResponse(f"{web}/accounts?connected=1")


