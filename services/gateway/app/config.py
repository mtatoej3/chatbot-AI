"""Configurazione del gateway da variabili d'ambiente."""

from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=None, extra="ignore")

    jwt_secret: str
    jwt_algorithm: str = "HS256"

    auth_service_url: str = "http://auth-service:8000"
    chat_service_url: str = "http://chat-service:8000"
    document_service_url: str = "http://document-service:8000"
    ai_service_url: str = "http://ai-service:8000"

    max_upload_mb: int = 20
    max_files_per_upload: int = 10

    # Rate limit (RNF-08): richieste al minuto per utente o API key
    rate_limit_per_minute: int = 300
    chat_rate_limit_per_minute: int = 60
    login_rate_limit_per_minute: int = 10

    api_key_cache_seconds: int = 30
    cors_origins: str = "http://localhost,http://localhost:5173"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def max_request_bytes(self) -> int:
        # margine per l'overhead multipart e per più file in un'unica richiesta
        return self.max_upload_mb * 1024 * 1024 * self.max_files_per_upload + 1024 * 1024


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
