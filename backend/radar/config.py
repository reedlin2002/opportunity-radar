"""Process configuration.

Everything secret (API keys, tokens) comes from the environment only. Runtime preferences that a user may
change in the UI (AI provider, weights, budgets) live in the `user_settings` table instead; see
`radar.settings_store`.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import AliasChoices, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="RADAR_",
        env_file=(str(REPO_DIR / ".env"), str(BACKEND_DIR / ".env")),
        extra="ignore",
        populate_by_name=True,
    )

    database_url: str = Field(
        default="postgresql+psycopg://radar:radar_local_dev@127.0.0.1:5433/radar",
        validation_alias=AliasChoices("DATABASE_URL", "RADAR_DATABASE_URL"),
    )
    env: str = "development"
    version: str = "0.1.0"
    # Optional contact URL appended to the User-Agent so source operators can reach the instance owner.
    # Left empty by default: we do not send personal details to third parties unless the owner opts in.
    contact_url: str = ""
    cors_origins: list[str] = [
        "http://localhost:5180",
        "http://127.0.0.1:5180",
        "http://localhost:8080",
        "http://127.0.0.1:8080",
    ]
    timezone: str = "Asia/Taipei"
    log_level: str = "INFO"
    log_json: bool = False

    # Protects POST /api/internal/tick (used by Cloud Scheduler when no long-running worker exists).
    internal_token: SecretStr | None = None

    # Agent API (/api/agent/v1): read-only access for AI agents (Skill CLI, MCP server).
    # Comma-separated bearer tokens (several allow rotation). Without tokens the Agent API is open in
    # development and refuses to serve when RADAR_ENV=production.
    agent_api_tokens: SecretStr | None = Field(
        default=None, validation_alias=AliasChoices("RADAR_AGENT_API_TOKENS", "RADAR_AGENT_API_TOKEN")
    )
    agent_rate_limit_per_minute: int = 120
    agent_statement_timeout_ms: int = 8000
    # Serve only /api/agent/v1 and /api/health (a public, read-only deployment of the same image).
    agent_only: bool = False
    # Run the worker loop inside the API process (single-process local runs).
    embedded_worker: bool = False
    worker_poll_seconds: float = 5.0
    # Turn due schedules into jobs inside the worker loop. Disabled only in end-to-end tests.
    scheduler_enabled: bool = True

    # Embeddings: fastembed (local ONNX, default) | hashing (offline fallback, used in tests) | ollama | openai
    embedding_provider: str = "fastembed"
    embedding_model: str = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
    model_cache_dir: str = str(BACKEND_DIR / ".cache" / "models")

    # Test seam: when set, source adapters read recorded HTTP responses from this directory instead of the
    # network. Never set this outside automated tests; the UI shows a banner when it is active.
    source_fixtures_dir: str | None = None

    # Secrets (environment only, never stored in the database or returned by the API).
    github_token: SecretStr | None = Field(default=None, validation_alias=AliasChoices("GITHUB_TOKEN", "RADAR_GITHUB_TOKEN"))
    hf_token: SecretStr | None = Field(default=None, validation_alias=AliasChoices("HF_TOKEN", "RADAR_HF_TOKEN"))
    anthropic_api_key: SecretStr | None = Field(
        default=None, validation_alias=AliasChoices("ANTHROPIC_API_KEY", "RADAR_ANTHROPIC_API_KEY")
    )
    openai_api_key: SecretStr | None = Field(
        default=None, validation_alias=AliasChoices("OPENAI_API_KEY", "RADAR_OPENAI_API_KEY")
    )
    gemini_api_key: SecretStr | None = Field(
        default=None, validation_alias=AliasChoices("GEMINI_API_KEY", "GOOGLE_API_KEY", "RADAR_GEMINI_API_KEY")
    )
    openai_compatible_api_key: SecretStr | None = Field(
        default=None, validation_alias=AliasChoices("OPENAI_COMPATIBLE_API_KEY", "RADAR_OPENAI_COMPATIBLE_API_KEY")
    )
    ollama_base_url: str = Field(
        default="http://127.0.0.1:11434", validation_alias=AliasChoices("OLLAMA_BASE_URL", "RADAR_OLLAMA_BASE_URL")
    )

    @property
    def user_agent(self) -> str:
        suffix = f"; +{self.contact_url}" if self.contact_url else ""
        return f"Radar/{self.version} (self-hosted market research{suffix})"

    def agent_tokens(self) -> list[str]:
        if self.agent_api_tokens is None:
            return []
        return [t.strip() for t in self.agent_api_tokens.get_secret_value().split(",") if t.strip()]

    def configured_secrets(self) -> dict[str, bool]:
        return {
            "github": self.github_token is not None,
            "huggingface": self.hf_token is not None,
            "anthropic": self.anthropic_api_key is not None,
            "openai": self.openai_api_key is not None,
            "gemini": self.gemini_api_key is not None,
            "openai_compatible": self.openai_compatible_api_key is not None,
        }


@lru_cache
def get_settings() -> Settings:
    return Settings()
