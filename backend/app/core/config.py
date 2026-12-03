from __future__ import annotations

import os
from typing import List
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    PROJECT_NAME: str = "NEXUS-ReAct Planning Agent Platform"
    VERSION: str = "1.0.0"
    API_V1_STR: str = "/api/v1"
    ENVIRONMENT: str = Field(default="development", description="development | production | testing")
    DEBUG: bool = True

    # Database
    DATABASE_URL: str = Field(
        default=(
            "sqlite+aiosqlite:////tmp/nexus.db"
            if os.environ.get("VERCEL")
            else "sqlite+aiosqlite:///./nexus.db"
        ),
        description="Async database connection string (PostgreSQL or SQLite fallback)",
    )
    DB_ECHO: bool = False

    # Redis (Locks, Queues, Pub/Sub with in-memory fallback)
    REDIS_URL: str = "redis://localhost:6379/0"
    USE_IN_MEMORY_REDIS_FALLBACK: bool = True

    # Security & Cryptography
    SECRET_KEY: str = Field(
        default="nexus-dev-secret-key-32-bytes-super-safe-must-change-prod!",
        description="Master secret key for token signing",
    )
    VAULT_MASTER_KEY: str = Field(
        default="0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef",
        description="32-byte hex master key for AES-256-GCM envelope encryption",
    )
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    API_KEY_PREFIX: str = "nx_"

    # CORS
    CORS_ORIGINS: List[str] = [
        "http://localhost:3000",
        "http://localhost:5173",
        "http://127.0.0.1:3000",
        "http://127.0.0.1:5173",
        "*",
    ]
    BACKEND_CORS_ORIGINS: List[str] = [
        "http://localhost:3000",
        "http://localhost:5173",
        "http://127.0.0.1:3000",
        "http://127.0.0.1:5173",
        "*",
    ]

    # Engine Defaults
    MAX_CONCURRENT_TASKS: int = 20
    DEFAULT_TOOL_TIMEOUT_SECONDS: float = 30.0
    CIRCUIT_BREAKER_FAILURE_THRESHOLD: int = 5
    CIRCUIT_BREAKER_RESET_TIMEOUT_SECONDS: float = 60.0

    # Rate Limiting
    RATE_LIMIT_PER_MINUTE_USER: int = 120
    RATE_LIMIT_PER_MINUTE_IP: int = 300

    # LLM Settings
    LLM_PROVIDER: str = "mock"
    OPENAI_API_KEY: str | None = None
    ANTHROPIC_API_KEY: str | None = None


settings = Settings()
