import os
from functools import lru_cache
from urllib.parse import quote

from pydantic import Field, computed_field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    app_name: str = "FastAPI Monolith Template"
    app_version: str = "1"
    debug: bool = False
    docs_enabled: bool = Field(default_factory=lambda: os.environ.get("DOCS_DEV_DEFAULT") == "true")
    port: int = 8000
    api_prefix: str = "/api/v1"
    shutdown_timeout: int = 10

    # Database
    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/fastapi_monolith"
    database_echo: bool = False
    database_pool_size: int = 5
    database_max_overflow: int = 10

    # Redis
    redis_host: str = "localhost"
    redis_port: int = 6379
    redis_password: str = ""
    redis_ttl: int = 3600

    # Logging
    log_level: str = "info"
    log_json: bool = True

    # CORS
    cors_enabled: bool = True
    cors_origin: str = "http://localhost:3000"

    # Rate limiting
    throttle_limit: str = "100/minute"
    # Proxies in front of the app that append to X-Forwarded-For. 0 ignores the header.
    trust_proxy_hops: int = Field(default=0, ge=0, le=10)

    # Metrics
    metrics_enabled: bool = True

    # Tracing
    otel_enabled: bool = True
    otel_service_name: str = "fastapi-template-monolith"
    otel_exporter_otlp_traces_endpoint: str = "http://localhost:4318/v1/traces"

    @computed_field  # type: ignore[prop-decorator]
    @property
    def sync_database_url(self) -> str:
        """Sync URL for Alembic migrations (replaces asyncpg with psycopg)."""
        return self.database_url.replace("+asyncpg", "")

    @computed_field  # type: ignore[prop-decorator]
    @property
    def redis_url(self) -> str:
        """Redis URL shared by app clients and rate-limit storage."""
        password = f":{quote(self.redis_password, safe='')}@" if self.redis_password else ""
        return f"redis://{password}{self.redis_host}:{self.redis_port}/0"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
