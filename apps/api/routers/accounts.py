from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from threads_core.crypto import get_cipher
from threads_core.database import get_db
from threads_core.models import Account
from threads_core.schemas import AccountOut, AccountUpdate, ConnectTokenBody, QuotaOut
from threads_core.services.threads import ThreadsAPIError, get_threads_service, ThreadsOAuthService

from .oauth_helpers import save_account_from_token

router = APIRouter()


@router.get("", response_model=list[AccountOut])
async def list_accounts(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Account).order_by(Account.created_at.desc()))
    return list(result.scalars())


@router.post("/connect-token", response_model=AccountOut)
async def connect_with_token(body: ConnectTokenBody, db: AsyncSession = Depends(get_db)):
    try:
        return await save_account_from_token(db, body.access_token.strip())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ThreadsAPIError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid token: {exc}") from exc


@router.get("/{account_id}", response_model=AccountOut)
async def get_account(account_id: str, db: AsyncSession = Depends(get_db)):
    account = await db.get(Account, account_id)
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")
    return account


@router.patch("/{account_id}", response_model=AccountOut)
async def update_account(
    account_id: str,
    body: AccountUpdate,
    db: AsyncSession = Depends(get_db),
):
    account = await db.get(Account, account_id)
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")
    if body.username is not None:
        account.username = body.username
    if body.persona_config is not None:
        account.persona_config = body.persona_config.model_dump()
    return account


@router.delete("/{account_id}")
async def delete_account(account_id: str, db: AsyncSession = Depends(get_db)):
    account = await db.get(Account, account_id)
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")
    await db.delete(account)
    return {"ok": True}


@router.post("/{account_id}/refresh-token", response_model=AccountOut)
async def refresh_account_token(account_id: str, db: AsyncSession = Depends(get_db)):
    account = await db.get(Account, account_id)
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")

    cipher = get_cipher()
    current_token = cipher.decrypt(account.encrypted_token)
    oauth = ThreadsOAuthService()
    try:
        refreshed = await oauth.refresh_token(current_token)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Refresh failed: {exc}") from exc

    account.encrypted_token = cipher.encrypt(refreshed["access_token"])
    account.token_expires_at = refreshed["expires_at"]
    return account


@router.get("/{account_id}/quota", response_model=QuotaOut)
async def get_account_quota(account_id: str, db: AsyncSession = Depends(get_db)):
    account = await db.get(Account, account_id)
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")

    service = get_threads_service(account.encrypted_token)
    try:
        limit = await service.get_publishing_limit(account.threads_user_id)
        data = limit.get("data", [{}])[0] if limit.get("data") else limit
        config = data.get("config", {})
        reply_config = data.get("reply_config", {})
        return QuotaOut(
            quota_usage=int(data.get("quota_usage", 0)),
            quota_total=int(config.get("quota_total", 250)),
            reply_quota_usage=int(data.get("reply_quota_usage", 0)),
            reply_quota_total=int(reply_config.get("quota_total", 1000)),
        )
    except ThreadsAPIError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/{account_id}/token-status")
async def token_status(account_id: str, db: AsyncSession = Depends(get_db)):
    account = await db.get(Account, account_id)
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")
    expires = account.token_expires_at
    days_left = None
    if expires:
        if expires.tzinfo is None:
            expires = expires.replace(tzinfo=timezone.utc)
        days_left = (expires - datetime.now(timezone.utc)).days
    return {
        "expires_at": account.token_expires_at,
        "days_left": days_left,
        "needs_refresh": days_left is not None and days_left < 7,
    }
