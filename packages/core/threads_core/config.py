from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_secret_key: str = "change-me"
    encryption_key: str = "change-me"
    api_host: str = "127.0.0.1"
    api_port: int = 8787
    web_url: str = "http://localhost:3000"
    api_url: str = "http://localhost:8787"

    database_url: str = f"sqlite+aiosqlite:///{PROJECT_ROOT / 'data' / 'threads.db'}"

    redis_url: str = "redis://localhost:6379/0"
    celery_broker_url: str = "redis://localhost:6379/0"
    celery_result_backend: str = "redis://localhost:6379/1"

    meta_app_id: str = ""
    meta_app_secret: str = ""
    # Use Threads-specific credentials from App settings > Basic (box below main App ID)
    threads_app_id: str = ""
    threads_app_secret: str = ""
    meta_redirect_uri: str = "http://localhost:8787/api/oauth/callback"

    ai_base_url: str = "http://localhost:11434/v1"
    ai_api_key: str = "ollama"
    ai_model: str = "llama3.2"

    media_public_base_url: str = ""
    media_storage_path: str = str(PROJECT_ROOT / "data" / "media")

    threads_api_base: str = "https://graph.threads.net/v1.0"
    threads_oauth_base: str = "https://threads.net/oauth/authorize"
    threads_token_url: str = "https://graph.threads.net/oauth/access_token"
    threads_scopes: str = "threads_basic,threads_content_publish,threads_keyword_search"

    # Scraper
    scrape_timezone: str = "Asia/Jakarta"
    github_token: str = ""
    twitter_bearer_token: str = ""
    twitter_search_query: str = (
        "(AI OR LLM OR OpenAI OR Claude OR programming OR developer OR framework OR "
        "cybersecurity OR vulnerability OR CVE OR open source OR Show HN) "
        "-is:retweet -is:reply lang:en"
    )
    rsshub_base_url: str = "https://rsshub.app"
    reddit_client_id: str = ""
    reddit_client_secret: str = ""


@lru_cache
def get_settings() -> Settings:
    return Settings()


def reload_settings() -> Settings:
    get_settings.cache_clear()
    return get_settings()
