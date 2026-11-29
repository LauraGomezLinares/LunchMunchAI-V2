"""config de la app desde las variables del entorno."""

from functools import lru_cache
from typing import Annotated

from pydantic import BeforeValidator, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


def _parse_origins(value: str | list[str]) -> list[str]:
    if isinstance(value, list):
        return value
    return [origin.strip() for origin in value.split(",") if origin.strip()]


class Settings(BaseSettings):
    """config requerida para la api y su auth"""

    model_config = SettingsConfigDict(
        env_file=(".env", "backend/.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    firebase_credentials_path: str = Field(
        default="", validation_alias="FIREBASE_CREDENTIALS_PATH"
    )
    firebase_project_id: str = Field(default="", validation_alias="FIREBASE_PROJECT_ID")
    jwt_secret: str = Field(
        default="change-me-in-production", validation_alias="JWT_SECRET"
    )
    jwt_algorithm: str = Field(default="HS256", validation_alias="JWT_ALGORITHM")
    access_token_expire_minutes: int = Field(
        default=60, validation_alias="ACCESS_TOKEN_EXPIRE_MINUTES", gt=0
    )
    database_url: str = Field(
        default="sqlite:///./meal_muse.db", validation_alias="DATABASE_URL"
    )
    db_pool_size: int = Field(default=20, validation_alias="DB_POOL_SIZE", gt=0)
    db_max_overflow: int = Field(default=30, validation_alias="DB_MAX_OVERFLOW", ge=0)
    db_pool_timeout: int = Field(default=30, validation_alias="DB_POOL_TIMEOUT", gt=0)
    cors_origins: Annotated[list[str], BeforeValidator(_parse_origins)] = Field(
        default_factory=lambda: ["http://localhost:8081"],
        validation_alias="CORS_ORIGINS",
    )


@lru_cache
def get_settings() -> Settings:
    """retorna la config de la app almacenada en cache"""
    return Settings()


settings = get_settings()
