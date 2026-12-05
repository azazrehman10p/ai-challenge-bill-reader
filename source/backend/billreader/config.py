from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

ExtractionMode = Literal["local", "hybrid"]
Effort = Literal["low", "medium", "high"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(".env", "../.env"), extra="ignore")

    model_provider: str = "anthropic"
    model_name: str = "claude-haiku-4-5"
    llm_effort: Effort = "medium"
    llm_timeout_s: float = 120
    anthropic_api_key: str | None = None
    gemini_api_key: str | None = None

    extraction_mode: ExtractionMode = "hybrid"
    ocr_model: str = "medium"
    data_dir: Path = Path("data")
    output_dir: Path = Path("../../output")
    max_upload_mb: int = 10
    cors_origins: str = "http://localhost:3000"

    @property
    def db_path(self) -> Path:
        return self.data_dir / "billreader.db"

    @property
    def upload_dir(self) -> Path:
        return self.data_dir / "uploads"


@lru_cache
def get_settings() -> Settings:
    return Settings()
