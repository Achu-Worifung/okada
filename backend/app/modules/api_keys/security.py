"""Generation and hashing of partner API keys.

Keys are opaque random strings (``sk_live_<random>``), never JWTs — so the mobile
JWT path in :mod:`app.core.security` is untouched. Only the SHA-256 hash is stored;
lookups hash the presented key and match on the digest.
"""
from __future__ import annotations

import hashlib
import secrets

_KEY_BYTES = 32  # 256 bits of entropy
PREFIX_LEN = 14  # e.g. "sk_live_a1b2c3" — enough to identify, not to reconstruct


def generate_key() -> tuple[str, str]:
    """Return ``(raw_key, key_prefix)``. The raw key is shown to the partner once."""
    raw = f"sk_live_{secrets.token_urlsafe(_KEY_BYTES)}"
    return raw, raw[:PREFIX_LEN]


def hash_key(raw: str) -> str:
    """SHA-256 hex digest of a raw key — what we store and compare against."""
    return hashlib.sha256(raw.encode()).hexdigest()


def generate_secret() -> str:
    """A webhook signing secret (hex, fits the 64-char column)."""
    return secrets.token_hex(32)
