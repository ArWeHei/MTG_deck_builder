"""Runtime configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables.

    Attributes:
        llm_provider: LLM backend name.
        llm_model: Model identifier for the selected provider.
        openai_api_key: OpenAI API key when using the OpenAI provider.
        anthropic_api_key: Anthropic API key when using the Anthropic provider.
        google_api_key: Google API key when using the Google provider.
        sqlite_path: Path to the SQLite database file.
        scryfall_base_url: Base URL for Scryfall API requests.
        log_level: Application log level.
        max_curation_iters: Maximum curation passes in graph workflow.
    """

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    llm_provider: str = Field(default="openai", alias="LLM_PROVIDER")
    llm_model: str = Field(default="gpt-4o-mini", alias="LLM_MODEL")
    openai_api_key: str | None = Field(default=None, alias="OPENAI_API_KEY")
    anthropic_api_key: str | None = Field(default=None, alias="ANTHROPIC_API_KEY")
    google_api_key: str | None = Field(default=None, alias="GOOGLE_API_KEY")
    sqlite_path: Path = Field(default=Path("./data/mtg.db"), alias="SQLITE_PATH")
    scryfall_base_url: str = Field(default="https://api.scryfall.com", alias="SCRYFALL_BASE_URL")
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")
    max_curation_iters: int = Field(default=3, alias="MAX_CURATION_ITERS")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return a cached settings instance.

    Returns:
        Settings: Parsed application settings.
    """

    return Settings()
