from __future__ import annotations

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Stream configuration file
    streams_config_path: str = "config/streams.yaml"

    # Multi-server identification
    server_id: str = "server-1"
    server_name: str = "OTT Server 1 (Primary)"
    server_port: int = 8000

    # Application settings
    log_level: str = "INFO"
    app_host: str = "0.0.0.0"
    app_port: int = 8000

    @field_validator("log_level")
    @classmethod
    def validate_log_level(cls, v: str) -> str:
        allowed = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
        upper = v.upper()
        if upper not in allowed:
            raise ValueError(f"log_level must be one of {allowed}")
        return upper


settings = Settings()
