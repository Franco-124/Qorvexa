"""``qorvexa-admin``: admin tasks run inside the backend container.

``qorvexa-admin bootstrap`` creates the admin when none exists. The container runs it after the
migrations and before the server, so a missing admin configuration stops the start (ADR 0006).
"""

import argparse
import asyncio
import logging
from collections.abc import Sequence

from sqlalchemy.exc import SQLAlchemyError

from app.auth.bootstrap import BootstrapError, bootstrap_admin
from app.core.config import Settings
from app.core.database import create_engine, create_session_factory
from app.core.errors import ApiError
from app.core.logging import configure_logging

logger = logging.getLogger("qorvexa.admin")


async def _bootstrap(settings: Settings) -> bool:
    engine = create_engine(settings)
    try:
        factory = create_session_factory(engine)
        return await bootstrap_admin(factory, settings.admin_email, settings.admin_password)
    finally:
        await engine.dispose()


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="qorvexa-admin", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("bootstrap", help="create the admin if none exists")
    parser.parse_args(argv)

    settings = Settings()
    configure_logging(settings.log_level)
    try:
        created = asyncio.run(_bootstrap(settings))
    except (BootstrapError, ApiError) as exc:
        logger.error("admin_bootstrap_failed", extra={"reason": str(exc)})
        return 1
    except (SQLAlchemyError, OSError) as exc:
        # Only the type: driver messages can carry the host and user of the connection URL.
        logger.error("admin_bootstrap_failed", extra={"error_type": type(exc).__name__})
        return 1
    logger.info("admin_created" if created else "admin_exists")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
