"""Admin password hashing with Argon2id (ADR 0006)."""

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

# argon2-cffi defaults to Argon2id with the RFC 9106 low-memory profile. Stateless, so shared.
_HASHER = PasswordHasher()


def hash_password(password: str) -> str:
    """Hash with a random salt. CPU-bound (tens of ms): call it off the event loop."""
    return _HASHER.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    """Return whether ``password`` matches. Malformed hashes never match. CPU-bound."""
    try:
        return _HASHER.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False
