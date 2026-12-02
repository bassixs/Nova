"""Idempotent CLI seed script: python -m app.cli.seed."""

import asyncio
import json
import logging

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.db.session import create_engine_and_sessionmaker
from app.services.seed import seed_database

logger = logging.getLogger("novalab.cli.seed")


async def run_seed() -> dict[str, object]:
    """Execute database seed using current environment settings."""
    settings = get_settings()
    engine, session_factory = create_engine_and_sessionmaker(settings.database_url)
    try:
        async with session_factory() as session:
            result = await seed_database(session, settings)
            logger.info("Seed completed", extra={"extra_data": result})
            return result
    finally:
        await engine.dispose()


def main() -> None:
    """CLI entry point."""
    settings = get_settings()
    configure_logging(settings.log_level)
    result = asyncio.run(run_seed())
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
