"""
Application configuration module.

Why this is designed this way:
Centralizes environment-driven settings via Pydantic v2 `BaseSettings` so that
local development, pytest, and Docker Compose share one validated configuration
contract without scattered `os.getenv` calls.
"""

from functools import lru_cache
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    APP_NAME: str = "BatchLedger"
    ENV: str = "development"
    DATABASE_URL: str = "postgresql+psycopg://batchledger:batchledger_dev@localhost:5432/batchledger"
    JWT_SECRET_KEY: str = "dev-secret-change-in-production-32bytes"
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 480
    COOKIE_NAME: str = "batchledger_access_token"
    COOKIE_SECURE: bool = False
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"
    STATIC_DIR: str = ""
    SELLER_NAME: str = "BatchLedger Foods Pvt Ltd"
    SELLER_GSTIN: str = "33AABCB1234F1Z5"
    SELLER_STATE_CODE: str = "33"
    SELLER_STATE_NAME: str = "Tamil Nadu"
    SELLER_ADDRESS: str = "Plot 14, SIDCO Industrial Estate, Tiruchirappalli, Tamil Nadu 620015"

    @field_validator("DATABASE_URL", mode="before")
    @classmethod
    def normalize_database_url(cls, value: str) -> str:
        if isinstance(value, str):
            if value.startswith("postgres://"):
                return "postgresql+psycopg://" + value[len("postgres://") :]
            if value.startswith("postgresql://"):
                return "postgresql+psycopg://" + value[len("postgresql://") :]
        return value

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
