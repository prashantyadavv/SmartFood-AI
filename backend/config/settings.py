"""Typed application configuration sourced from environment variables."""

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings for the SmartFood AI API."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "SmartFood AI"
    app_version: str = "0.1.0"
    environment: str = "development"
    debug: bool = True
    api_v1_prefix: str = "/api/v1"
    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:5173"])
    database_url: str = "mysql+asyncmy://smartfood:smartfood@localhost:3306/smartfood"
    jwt_secret_key: str = "change-this-development-secret-to-a-long-random-value"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = Field(default=60, gt=0, le=1440)
    whatsapp_access_token: str = ""
    whatsapp_phone_number_id: str = ""
    whatsapp_verify_token: str = ""
    whatsapp_api_version: str = "v23.0"
    whatsapp_app_secret: str = ""
    whatsapp_request_timeout_seconds: float = Field(default=10.0, gt=0, le=60)
    whatsapp_max_retries: int = Field(default=2, ge=0, le=5)
    
    razorpay_key_id: str = ""
    razorpay_key_secret: str = ""
    razorpay_webhook_secret: str = "smartfood_dev_razorpay_webhook"


@lru_cache
def get_settings() -> Settings:
    """Return a cached settings object for the process lifetime."""
    return Settings()
