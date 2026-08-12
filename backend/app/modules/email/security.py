"""Generation and hashing of email-verification tokens.

Same shape as :mod:`app.modules.api_keys.security`, and for the same reason:
only the digest is stored, so the database never holds a working link.
"""
from __future__ import annotations

import hashlib
import secrets

_TOKEN_BYTES = 32  # 256 bits — a link that lands in a mailbox is guessed at, not brute-forced


def generate_token() -> str:
    """A URL-safe, single-use verification token. Shown only in the email."""
    return secrets.token_urlsafe(_TOKEN_BYTES)


def hash_token(raw: str) -> str:
    """SHA-256 hex digest — what is stored and compared against."""
    return hashlib.sha256(raw.encode()).hexdigest()
