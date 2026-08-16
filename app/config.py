from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import Optional


class Settings(BaseSettings):
    DATABASE_URL: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/linkplease"
    PSEUDOGRAM_BASE_URL: str = "https://pseudogram-api.onrender.com"
    PSEUDOGRAM_API_KEY: str = "test_api_key_secret"
    WEBHOOK_SECRET: Optional[str] = None  # Falls back to PSEUDOGRAM_API_KEY if not explicitly set
    MAX_DM_ATTEMPTS: int = 5
    LOG_LEVEL: str = "INFO"
    
    # Reconciliation polling interval in seconds
    RECONCILIATION_INTERVAL_SECONDS: float = 3.0
    # Background worker poll interval in seconds
    WORKER_POLL_INTERVAL_SECONDS: float = 0.5

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )

    def get_webhook_secret(self) -> str:
        return self.WEBHOOK_SECRET if self.WEBHOOK_SECRET else self.PSEUDOGRAM_API_KEY

    def get_async_database_url(self) -> str:
        url = self.DATABASE_URL
        if url.startswith("postgres://"):
            url = url.replace("postgres://", "postgresql+asyncpg://", 1)
        elif url.startswith("postgresql://") and not url.startswith("postgresql+asyncpg://"):
            url = url.replace("postgresql://", "postgresql+asyncpg://", 1)
        return url


settings = Settings()
