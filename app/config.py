from functools import lru_cache
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # Database
    DATABASE_URL: str = "postgresql+asyncpg://txn_user:txn_pass@localhost:5432/txn_db"

    # Redis / Celery
    REDIS_URL: str = "redis://localhost:6379/0"

    GROQ_API_KEY: str = ""

    # Upload
    UPLOAD_DIR: str = "./uploads"
    MAX_UPLOAD_MB: int = 5

    # Domestic merchants for currency-mismatch detection (comma-separated in env)
    DOMESTIC_MERCHANTS: str = "Swiggy,Zomato,Ola,Uber,IRCTC,BigBasket,Flipkart,Myntra,PhonePe,Paytm"

    # App
    APP_ENV: str = "development"
    LOG_LEVEL: str = "INFO"

    @property
    def domestic_merchant_set(self) -> set:
        return {m.strip().lower() for m in self.DOMESTIC_MERCHANTS.split(",")}

    @property
    def max_upload_bytes(self) -> int:
        return self.MAX_UPLOAD_MB * 1024 * 1024


@lru_cache
def get_settings() -> Settings:
    return Settings()
