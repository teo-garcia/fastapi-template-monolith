from collections.abc import AsyncGenerator
from pathlib import Path
from unittest.mock import AsyncMock

import pytest_asyncio
from dotenv import load_dotenv
from httpx import ASGITransport, AsyncClient
from pytest import MonkeyPatch
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.config.settings import Settings, get_settings
from app.modules.tasks.models import Task  # noqa: F401
from app.shared.database.base import Base
from app.shared.database.engine import get_db
from app.shared.redis.client import get_redis
from tests.database_safety import require_test_database, require_test_env_file

ENV_TEST_PATH = Path(__file__).resolve().parent.parent / ".env.test"
ENV_TEST_EXAMPLE_PATH = Path(__file__).resolve().parent.parent / ".env.test.example"
ENV_TEST_SOURCE = ENV_TEST_PATH if ENV_TEST_PATH.is_file() else ENV_TEST_EXAMPLE_PATH

require_test_env_file(ENV_TEST_SOURCE)
load_dotenv(ENV_TEST_SOURCE, override=False)


def get_test_settings() -> Settings:
    settings = Settings(_env_file=ENV_TEST_SOURCE)
    require_test_database(settings.database_url)
    return settings


@pytest_asyncio.fixture
async def client(monkeypatch: MonkeyPatch) -> AsyncGenerator[AsyncClient, None]:
    settings = get_test_settings()
    monkeypatch.setenv("API_PREFIX", settings.api_prefix)
    monkeypatch.setenv("DOCS_ENABLED", "true")
    get_settings.cache_clear()
    engine = create_async_engine(settings.database_url, echo=False)

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    test_session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async def _override_db() -> AsyncGenerator[AsyncSession, None]:
        async with test_session_factory() as session:
            yield session

    mock_redis: AsyncMock = AsyncMock()
    mock_redis.ping = AsyncMock(return_value=True)
    mock_redis.aclose = AsyncMock()

    from app.main import create_app

    app = create_app()
    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_redis] = lambda: mock_redis
    app.dependency_overrides[get_settings] = get_test_settings

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()
    get_settings.cache_clear()
