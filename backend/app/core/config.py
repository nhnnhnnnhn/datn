from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from pydantic_settings import BaseSettings, SettingsConfigDict

# Always load backend/.env regardless of process cwd (overrides stale shell exports)
_ENV_FILE = Path(__file__).resolve().parents[2] / ".env"
load_dotenv(_ENV_FILE, override=True)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(_ENV_FILE),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = "postgresql://postgres:postgres@localhost:5432/public"
    secret_key: str = "default-secret-key"
    access_token_expire_minutes: int = 60
    password_reset_expire_minutes: int = 30
    # SMTP for password-reset emails (leave smtp_host empty to skip sending).
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    smtp_use_tls: bool = True
    # Empty = heuristic grading / rule-based quizzes (no LLM call)
    llm_api_key: str = ""
    # Set in .env (e.g. google/gemini-3.1-flash-lite on OpenRouter)
    llm_model: str = ""
    # OpenAI-compatible base URL (OpenRouter, Gemini proxy, local gateway). Empty = auto.
    llm_base_url: str = ""
    # When true, quiz generation may call the LLM for meaning/reverse/fill_blank.
    quiz_use_llm: bool = False
    # Google AI Studio key: Gemini models called directly (not through OpenRouter).
    gemini_api_key: str = ""
    # "single" = grade with llm_model; "routed" = pick the model per idiom from the
    # VIVID benchmark tables (topic x linguistic trait), see ai/grading/router.py.
    grading_strategy: str = "single"
    # JSON map benchmark model name -> API id for routed grading. Empty = default map.
    grading_models: str = ""
    # Decision model that screens answers before grading (e.g. typesafe/jev-1.14). Empty = off.
    gate_model: str = ""
    # Block only when the decision model is at least this sure.
    gate_threshold: float = 0.7
    # Embedding model for "similar meaning" search (OpenRouter id). Empty = off.
    embedding_model: str = ""
    # Public path prefix when behind nginx (/api → backend). Empty for local :8000.
    root_path: str = ""
    log_level: str = "INFO"
    # Dev only: echo each request's backend logs in the X-Debug-Logs response header.
    log_to_client: bool = False


@lru_cache
def get_settings() -> Settings:
    return Settings()
