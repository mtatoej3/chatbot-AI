from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=None, extra="ignore")

    database_url: str = "postgresql+asyncpg://docs_svc:docs_svc@postgres:5432/app"
    rabbitmq_url: str = "amqp://guest:guest@rabbitmq:5672/"
    index_queue: str = "documents.index"
    ai_service_url: str = "http://ai-service:8000"
    files_root: str = "/data/files"

    worker_concurrency: int = 2
    chunk_tokens: int = 800
    chunk_overlap: int = 100
    embed_batch_size: int = 16
    max_attempts: int = 3
    retry_base_delay_s: float = 5.0

    # RF-26 (Could): webhook chiamato al termine dell'indicizzazione
    indexing_webhook_url: str | None = None
    webhook_secret: str | None = None

    health_port: int = 8000


@lru_cache
def get_settings() -> Settings:
    return Settings()
