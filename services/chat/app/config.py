from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_SYSTEM_PROMPT = (
    "Sei l'assistente AI della piattaforma aziendale. Rispondi in italiano, in modo chiaro e preciso. "
    "Quando ti vengono forniti estratti di documenti, basa la risposta su di essi e cita le fonti "
    "usando il formato [Fonte N]. Se le informazioni non sono presenti negli estratti, dichiaralo "
    "esplicitamente invece di inventare."
)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=None, extra="ignore")

    database_url: str = "postgresql+asyncpg://chat_svc:chat_svc@postgres:5432/app"
    ai_service_url: str = "http://ai-service:8000"
    document_service_url: str = "http://document-service:8000"

    rag_top_k: int = 5
    history_messages: int = 20
    history_char_budget: int = 12000
    source_excerpt_chars: int = 400
    system_prompt: str = DEFAULT_SYSTEM_PROMPT


@lru_cache
def get_settings() -> Settings:
    return Settings()
