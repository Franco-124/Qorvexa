"""Create the admin on first start from QORVEXA_ADMIN_EMAIL / QORVEXA_ADMIN_PASSWORD (ADR 0006)."""

import re
from datetime import UTC, datetime

import anyio
from pydantic import SecretStr

from app.auth import repository
from app.auth.passwords import hash_password
from app.core.database import SessionFactory, transaction

MIN_PASSWORD_LENGTH = 12
MAX_PASSWORD_LENGTH = 128
_EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")


class BootstrapError(Exception):
    """The admin does not exist and cannot be created. The message names the variable to fix."""


def _validated(email: str | None, password: SecretStr | None) -> tuple[str, str]:
    if email is None or len(email) > 254 or not _EMAIL.fullmatch(email):
        raise BootstrapError("No admin exists: set QORVEXA_ADMIN_EMAIL to a valid email address.")
    if password is None:
        raise BootstrapError("No admin exists: set QORVEXA_ADMIN_PASSWORD.")
    secret = password.get_secret_value()
    if not MIN_PASSWORD_LENGTH <= len(secret) <= MAX_PASSWORD_LENGTH:
        raise BootstrapError(
            "QORVEXA_ADMIN_PASSWORD must be at least 12 characters and at most 128."
        )
    return email, secret


async def bootstrap_admin(
    factory: SessionFactory, email: str | None, password: SecretStr | None
) -> bool:
    """Create the admin if none exists. Return whether it was created.

    Once an admin exists the variables are ignored; the password changes through the API.
    """
    async with transaction(factory) as session:
        await repository.lock_admin_bootstrap(session)
        if await repository.admin_exists(session):
            return False
        valid_email, secret = _validated(email, password)
        password_hash = await anyio.to_thread.run_sync(hash_password, secret)
        await repository.create_admin(session, valid_email, password_hash, datetime.now(UTC))
    return True
