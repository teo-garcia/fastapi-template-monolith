import asyncio

import structlog
from sqlalchemy import delete

from app.config.settings import get_settings
from app.shared.logging.config import configure_logging

logger = structlog.get_logger("seed")

SEED_TASKS = [
    {
        "title": "Review onboarding checklist",
        "description": "Confirm the template health, docs, metrics, and task APIs.",
        "status": "PENDING",
        "priority": 3,
    },
    {
        "title": "Ship API contract polish",
        "description": "Validate pagination, errors, and OpenAPI schema examples.",
        "status": "IN_PROGRESS",
        "priority": 7,
    },
    {
        "title": "Archive completed setup",
        "description": "Keep a completed task available for filtering examples.",
        "status": "COMPLETED",
        "priority": 1,
    },
]


async def seed() -> None:
    from app.modules.tasks.models import Task
    from app.shared.database.engine import async_session_factory

    async with async_session_factory() as session:
        await session.execute(delete(Task))
        session.add_all(Task(**task) for task in SEED_TASKS)
        await session.commit()


async def main() -> None:
    configure_logging()
    try:
        settings = get_settings()
        configure_logging(settings.log_level, json_output=settings.log_json)
        from app.shared.database.engine import dispose_engine

        try:
            await seed()
        finally:
            await dispose_engine()
    except Exception:
        logger.error("seed_failed")
        raise SystemExit(1) from None
    logger.info("seed_completed", count=len(SEED_TASKS))


if __name__ == "__main__":
    asyncio.run(main())
