from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from threads_core.crypto import get_cipher
from threads_core.models import Account
from threads_core.services.threads import ThreadsOAuthService, ThreadsService


async def save_account_from_token(
    db: AsyncSession,
    access_token: str,
    *,
    threads_user_id: str = "",
    username: str = "",
) -> Account:
    access_token = access_token.strip()
    threads = ThreadsService(access_token)
    try:
        profile = await threads.get_profile()
        username = profile.get("username", username) or username
        if not threads_user_id:
            threads_user_id = str(profile.get("id", ""))
    except Exception as exc:
        raise ValueError(f"Token invalid or missing threads_basic permission: {exc}") from exc

    expires_at = None
    oauth = ThreadsOAuthService()
    try:
        long_data = await oauth.exchange_short_token(access_token)
        access_token = long_data["access_token"]
        expires_at = long_data["expires_at"]
    except Exception:
        pass

    if not threads_user_id:
        raise ValueError("Could not resolve Threads user from token")

    cipher = get_cipher()
    encrypted = cipher.encrypt(access_token)

    result = await db.execute(select(Account).where(Account.threads_user_id == threads_user_id))
    account = result.scalar_one_or_none()
    if account:
        account.encrypted_token = encrypted
        account.token_expires_at = expires_at
        account.username = username or account.username
    else:
        account = Account(
            username=username,
            threads_user_id=threads_user_id,
            encrypted_token=encrypted,
            token_expires_at=expires_at,
            persona_config={
                "tone": "casual, insightful",
                "language": "id",
                "max_length": 500,
                "niche": "AI, tech, productivity",
            },
        )
        db.add(account)

    await db.flush()
    return account
