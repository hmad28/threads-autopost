from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class PersonaConfig(BaseModel):
    tone: str = "santai, kayak ngobrol sama developer — tajam tapi gampang dibaca"
    language: str = "id"
    max_length: int = 500
    niche: str = "AI, programming, frameworks, vibe coding, cybersecurity, dev tools"


class AccountCreate(BaseModel):
    persona_config: PersonaConfig | None = None


class ConnectTokenBody(BaseModel):
    access_token: str = Field(min_length=10)


class ExchangeCodeBody(BaseModel):
    code: str = Field(min_length=5)
    redirect_uri: str | None = None


class AccountUpdate(BaseModel):
    username: str | None = None
    persona_config: PersonaConfig | None = None


class AccountOut(BaseModel):
    id: str
    username: str
    threads_user_id: str
    token_expires_at: datetime | None
    persona_config: dict[str, Any]
    created_at: datetime

    model_config = {"from_attributes": True}


class QuotaOut(BaseModel):
    quota_usage: int = 0
    quota_total: int = 250
    reply_quota_usage: int = 0
    reply_quota_total: int = 1000


class TopicOut(BaseModel):
    id: str
    title: str
    source_url: str
    source_name: str = ""
    summary: str
    ai_score: float | None
    ai_reason: str
    status: str
    published_at: datetime | None = None
    fetched_at: datetime
    created_at: datetime

    model_config = {"from_attributes": True}


class TopicStatusUpdate(BaseModel):
    status: str


class PostDraftCreate(BaseModel):
    topic_id: str | None = None
    account_id: str | None = None
    content: str
    media_refs: list[str] = Field(default_factory=list)
    media_type: str = "TEXT"
    image_prompt: str = ""


class PostDraftUpdate(BaseModel):
    content: str | None = None
    account_id: str | None = None
    media_refs: list[str] | None = None
    media_type: str | None = None
    status: str | None = None
    image_prompt: str | None = None


class PostDraftOut(BaseModel):
    id: str
    topic_id: str | None
    account_id: str | None
    content: str
    media_refs: list
    media_type: str
    image_prompt: str
    status: str
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class GenerateVariantsRequest(BaseModel):
    topic_id: str
    account_id: str | None = None
    count: int = Field(default=4, ge=1, le=8)


class ScheduledPostCreate(BaseModel):
    draft_id: str
    account_id: str
    scheduled_at: datetime | None = None


class ScheduledPostOut(BaseModel):
    id: str
    draft_id: str
    account_id: str
    scheduled_at: datetime
    status: str
    published_at: datetime | None
    threads_media_id: str | None
    container_id: str | None
    publish_result: str
    retry_count: int
    created_at: datetime
    draft: PostDraftOut | None = None

    model_config = {"from_attributes": True}


class AISettingsUpdate(BaseModel):
    ai_base_url: str | None = None
    ai_api_key: str | None = None
    ai_model: str | None = None


class AISettingsOut(BaseModel):
    ai_base_url: str
    ai_api_key: str
    ai_model: str


class AppSettingsUpdate(BaseModel):
    media_public_base_url: str | None = None


class AppSettingsOut(BaseModel):
    media_public_base_url: str
    meta_app_id: str
    meta_redirect_uri: str
    web_url: str


class ScraperSourceCreate(BaseModel):
    name: str
    url: str
    source_type: str = "rss"
    enabled: bool = True


class ScraperSourceOut(BaseModel):
    id: str
    name: str
    url: str
    source_type: str
    enabled: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class PublishNowRequest(BaseModel):
    draft_id: str
    account_id: str


class HealthOut(BaseModel):
    status: str
    database: str
