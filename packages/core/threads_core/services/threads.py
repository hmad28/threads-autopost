from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import urlencode

import httpx

from threads_core.config import get_settings
from threads_core.crypto import get_cipher


class ThreadsAPIError(Exception):
    def __init__(self, message: str, status_code: int | None = None, payload: Any = None):
        super().__init__(message)
        self.status_code = status_code
        self.payload = payload


class ThreadsService:
    def __init__(self, access_token: str) -> None:
        self.access_token = access_token
        self.settings = get_settings()
        self.base = self.settings.threads_api_base

    async def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict | None = None,
        data: dict | None = None,
    ) -> dict:
        url = f"{self.base}/{path.lstrip('/')}"
        query = {"access_token": self.access_token, **(params or {})}
        async with httpx.AsyncClient(timeout=60.0) as client:
            if method.upper() == "GET":
                resp = await client.get(url, params=query)
            else:
                resp = await client.post(url, params=query, data=data)
        try:
            payload = resp.json()
        except Exception:
            payload = {"raw": resp.text}
        if resp.status_code >= 400:
            raise ThreadsAPIError(
                payload.get("error", {}).get("message", resp.text),
                status_code=resp.status_code,
                payload=payload,
            )
        return payload

    async def get_profile(self) -> dict:
        return await self._request("GET", "me", params={"fields": "id,username,threads_profile_picture_url"})

    async def get_publishing_limit(self, user_id: str) -> dict:
        return await self._request(
            "GET",
            f"{user_id}/threads_publishing_limit",
            params={"fields": "quota_usage,config,reply_quota_usage,reply_config"},
        )

    async def create_text_container(self, user_id: str, text: str) -> str:
        result = await self._request(
            "POST",
            f"{user_id}/threads",
            data={"media_type": "TEXT", "text": text},
        )
        return str(result["id"])

    async def create_image_container(self, user_id: str, image_url: str, text: str = "") -> str:
        data: dict[str, str] = {"media_type": "IMAGE", "image_url": image_url}
        if text:
            data["text"] = text
        result = await self._request("POST", f"{user_id}/threads", data=data)
        return str(result["id"])

    async def create_carousel_item(self, user_id: str, image_url: str, text: str = "") -> str:
        data: dict[str, str] = {"media_type": "IMAGE", "image_url": image_url, "is_carousel_item": "true"}
        if text:
            data["text"] = text
        result = await self._request("POST", f"{user_id}/threads", data=data)
        return str(result["id"])

    async def create_carousel_container(
        self, user_id: str, children_ids: list[str], text: str = ""
    ) -> str:
        data: dict[str, str] = {
            "media_type": "CAROUSEL",
            "children": ",".join(children_ids),
        }
        if text:
            data["text"] = text
        result = await self._request("POST", f"{user_id}/threads", data=data)
        return str(result["id"])

    async def publish_container(self, user_id: str, creation_id: str) -> str:
        result = await self._request(
            "POST",
            f"{user_id}/threads_publish",
            data={"creation_id": creation_id},
        )
        return str(result.get("id", ""))

    async def keyword_search(
        self,
        q: str,
        *,
        search_mode: str = "KEYWORD",
        search_type: str = "RECENT",
        media_type: str = "TEXT",
        since: int | None = None,
        limit: int = 25,
    ) -> list[dict]:
        params: dict[str, str] = {
            "q": q,
            "search_mode": search_mode,
            "search_type": search_type,
            "media_type": media_type,
            "limit": str(min(limit, 100)),
            "fields": "id,text,media_type,permalink,timestamp,username,is_reply",
        }
        if since is not None:
            params["since"] = str(since)
        result = await self._request("GET", "keyword_search", params=params)
        return list(result.get("data") or [])

    async def publish_draft(
        self,
        user_id: str,
        content: str,
        media_type: str,
        media_urls: list[str],
    ) -> tuple[str, str]:
        media_type = media_type.upper()
        if media_type == "TEXT" or not media_urls:
            container_id = await self.create_text_container(user_id, content)
        elif media_type == "IMAGE":
            container_id = await self.create_image_container(user_id, media_urls[0], content)
        elif media_type == "CAROUSEL":
            if len(media_urls) < 2:
                raise ThreadsAPIError("Carousel requires at least 2 images")
            child_ids = []
            for idx, url in enumerate(media_urls):
                child_text = content if idx == 0 else ""
                child_ids.append(await self.create_carousel_item(user_id, url, child_text))
            container_id = await self.create_carousel_container(user_id, child_ids, content)
        else:
            raise ThreadsAPIError(f"Unsupported media type: {media_type}")

        media_id = await self.publish_container(user_id, container_id)
        return container_id, media_id


class ThreadsOAuthService:
    def __init__(self) -> None:
        self.settings = get_settings()

    @property
    def client_id(self) -> str:
        return self.settings.threads_app_id or self.settings.meta_app_id

    @property
    def client_secret(self) -> str:
        return self.settings.threads_app_secret or self.settings.meta_app_secret

    @staticmethod
    def resolve_redirect_uri(style: str | None = None, *, override: str | None = None) -> str:
        settings = get_settings()
        if override:
            return override
        uri = settings.meta_redirect_uri
        if style == "slash":
            return uri.rstrip("/") + "/"
        if style == "plain":
            return uri.rstrip("/")
        return uri

    def get_authorization_url(
        self,
        state: str,
        *,
        scopes: str | None = None,
        redirect_uri: str | None = None,
    ) -> str:
        params = {
            "client_id": self.client_id,
            "redirect_uri": redirect_uri or self.settings.meta_redirect_uri,
            "scope": scopes or self.settings.threads_scopes,
            "response_type": "code",
            "state": state,
        }
        return f"{self.settings.threads_oauth_base}?{urlencode(params)}"

    async def exchange_code(self, code: str, *, redirect_uri: str | None = None) -> dict:
        code = code.split("#")[0].strip()
        redirect = redirect_uri or self.settings.meta_redirect_uri
        async with httpx.AsyncClient(timeout=30.0) as client:
            short_resp = await client.post(
                self.settings.threads_token_url,
                data={
                    "client_id": self.client_id,
                    "client_secret": self.client_secret,
                    "grant_type": "authorization_code",
                    "redirect_uri": redirect,
                    "code": code,
                },
            )
            if short_resp.status_code >= 400:
                try:
                    err = short_resp.json()
                    msg = err.get("error_message") or err.get("error", {}).get("message") or short_resp.text
                except Exception:
                    msg = short_resp.text
                raise ThreadsAPIError(f"Token exchange failed: {msg}", status_code=short_resp.status_code)
            short_data = short_resp.json()
            short_token = short_data["access_token"]
            user_id = str(short_data.get("user_id", ""))
            long_data = await self.exchange_short_token(short_token)
            return {
                "access_token": long_data["access_token"],
                "user_id": user_id,
                "expires_at": long_data["expires_at"],
            }

    async def exchange_short_token(self, short_token: str) -> dict:
        async with httpx.AsyncClient(timeout=30.0) as client:
            long_resp = await client.get(
                "https://graph.threads.net/access_token",
                params={
                    "grant_type": "th_exchange_token",
                    "client_secret": self.client_secret,
                    "access_token": short_token,
                },
            )
            if long_resp.status_code >= 400:
                try:
                    err = long_resp.json()
                    msg = err.get("error_message") or long_resp.text
                except Exception:
                    msg = long_resp.text
                raise ThreadsAPIError(f"Long-lived token exchange failed: {msg}", status_code=long_resp.status_code)
            long_data = long_resp.json()
            expires_in = int(long_data.get("expires_in", 5184000))
            expires_at = datetime.now(timezone.utc) + timedelta(seconds=expires_in)
            return {
                "access_token": long_data["access_token"],
                "expires_at": expires_at,
            }

    async def refresh_token(self, access_token: str) -> dict:
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.get(
                "https://graph.threads.net/refresh_access_token",
                params={
                    "grant_type": "th_refresh_token",
                    "access_token": access_token,
                },
            )
            resp.raise_for_status()
            data = resp.json()
            expires_in = int(data.get("expires_in", 5184000))
            expires_at = datetime.now(timezone.utc) + timedelta(seconds=expires_in)
            return {"access_token": data["access_token"], "expires_at": expires_at}


def get_threads_service(encrypted_token: str) -> ThreadsService:
    token = get_cipher().decrypt(encrypted_token)
    return ThreadsService(token)
