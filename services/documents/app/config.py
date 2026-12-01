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
    max_upload_mb: int = 20
    max_files_per_upload: int = 10
    # Documenti rimasti nello stato "caricato" vengono ripubblicati in coda dopo questo intervallo
    requeue_after_seconds: int = 120

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024


@lru_cache
def get_settings() -> Settings:
    return Settings()
