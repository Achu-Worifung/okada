"""Encryption at rest for the credentials a fleet lends us.

A tenant on the cheap tier brings its own SMS aggregator account and its own
maps key (§3.4 of the plan): that is the honest version of "cost sits with the
fleet", and it means this database holds **other companies' API keys**. Those
are not ours to store in the clear. A dump of ``tenant_settings`` must not be a
working set of credentials for a dozen Ghanaian couriers' provider accounts.

Fernet, from ``cryptography`` — which is already installed as a dependency of
``python-jose[cryptography]``, so this adds no package. Fernet is AES-128-CBC
with an HMAC and a timestamp, which is the right shape here: authenticated, so a
tampered ciphertext fails loudly rather than decrypting to rubbish, and boring,
which is the most important property a crypto choice can have.

**The key is not the app's JWT secret.** Different lifetime, different blast
radius: rotating the signing secret should not make every stored credential
unreadable, and leaking it should not hand over the credentials too.
"""
from __future__ import annotations

import base64
import hashlib
from functools import lru_cache

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import Settings, get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)

#: How much of a stored credential the console may show. Enough for a person to
#: recognise which key they pasted; useless to anyone who reads it.
MASK_VISIBLE = 4


class CredentialsUnavailable(RuntimeError):
    """No encryption key is configured, so credentials cannot be read or written."""


@lru_cache(maxsize=1)
def _cipher_for(key: str) -> Fernet:
    # Any passphrase becomes a valid Fernet key by hashing to 32 bytes. That
    # means CREDENTIALS_KEY can be an ordinary secret string in the environment
    # rather than something the operator has to generate with a Python one-liner
    # — a deployment step nobody gets right the first time.
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(key.encode()).digest()))


def _cipher(settings: Settings | None = None) -> Fernet:
    settings = settings or get_settings()
    if not settings.credentials_key:
        raise CredentialsUnavailable(
            "CREDENTIALS_KEY is not configured, so provider credentials cannot "
            "be stored or read."
        )
    return _cipher_for(settings.credentials_key)


def encrypt(value: str, settings: Settings | None = None) -> str:
    """Ciphertext for storage. Empty in, empty out — "unset" is not a secret."""
    if not value:
        return ""
    return _cipher(settings).encrypt(value.encode()).decode()


def decrypt(value: str | None, settings: Settings | None = None) -> str | None:
    """Plaintext, or None if there is nothing stored or it cannot be read.

    Returns None rather than raising on a bad ciphertext. A credential that
    cannot be decrypted — the key was rotated, the row was copied between
    environments — should degrade to "this tenant has no key configured", which
    every caller already handles by falling back to the free provider. Failing
    the request instead would take a fleet's whole console down over a setting.
    """
    if not value:
        return None
    try:
        return _cipher(settings).decrypt(value.encode()).decode()
    except (InvalidToken, CredentialsUnavailable):
        logger.warning("credential_decrypt_failed")
        return None


def mask(value: str | None, settings: Settings | None = None) -> str | None:
    """What the console is allowed to show: a recognisable stub, never the key.

    ``None`` means nothing is stored, which the UI renders as "not set" — and is
    a different statement from "set but hidden", so the two must not collapse.
    """
    plain = decrypt(value, settings)
    if not plain:
        return None
    return f"…{plain[-MASK_VISIBLE:]}" if len(plain) > MASK_VISIBLE else "…"
