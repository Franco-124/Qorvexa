"""Opaque session tokens: random for the cookie, SHA-256 for the database (ADR 0006)."""

import hashlib
import secrets

TOKEN_BYTES = 32  # 256 bits


def new_session_token() -> str:
    return secrets.token_urlsafe(TOKEN_BYTES)


def hash_token(token: str) -> bytes:
    """High-entropy tokens need no slow hash; SHA-256 makes a database dump useless."""
    return hashlib.sha256(token.encode()).digest()
