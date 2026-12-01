"""Configurazione dei modelli da variabili d'ambiente (RNF-18)."""

from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=None, extra="ignore")

    ollama_base_url: str = "http://ollama:11434"
    ollama_chat_model: str = "llama3.1:8b"
    ollama_embed_model: str = "nomic-embed-text"
    ollama_pull_on_start: bool = True
    ollama_timeout_s: float = 300.0
    ollama_keep_alive: str = "10m"
    chat_temperature: float = 0.3
    # Usa il client finto deterministico (test, demo senza GPU/Ollama)
    llm_fake: bool = False
    embed_dim: int = 768


@lru_cache
def get_settings() -> Settings:
    return Settings()
