import os
from typing import Optional
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    ENV: str = "development"
    PORT: int = 8000
    DEMO_MODE: bool = False
    COOKIE_SECURE: bool = True
    SESSION_HOURS: int = Field(default=8, ge=1, le=168)
    DATABASE_URL: str = "sqlite:///./instance/nursevoice.db"
    
    # AI Clinical Extraction (Optional - falls back to Regex engine if None)
    GEMINI_API_KEY: Optional[str] = None
    GEMINI_MODEL: str = "gemini-3.5-flash-lite"
    EXTRACTION_TIMEOUT_SECONDS: float = 15.0
    
    # Wispr MCP Integration
    WISPR_MEETING_PATIENTS: dict[str, str] = {}  # operator-provisioned meeting ID -> patient UID
    WISPR_MCP_URL: str = "https://api.wisprflow.ai/connect/mcp"
    WISPR_MCP_OAUTH_TOKEN: Optional[str] = None
    WISPR_CREDENTIALS_DIR: Optional[str] = None

    # Reverse Proxy Trusted Origins (Exact scheme://host[:port], comma-separated or list)
    TRUSTED_ORIGINS: list[str] = []

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )


settings = Settings()
