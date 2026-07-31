"""Password hashing for developer-portal logins.

PBKDF2-HMAC-SHA256 from the standard library — no new dependency, and strong
enough for a portal login when run at an OWASP-scale iteration count. The digest
is stored self-describing::

    pbkdf2_sha256$<iterations>$<b64 salt>$<b64 digest>

so the cost can be raised later without invalidating existing hashes: every
verification uses the parameters recorded in the hash it is checking against.

Hashing at this cost takes a few hundred milliseconds, which would stall the
event loop — callers run these through ``anyio.to_thread``. See
:class:`~app.modules.developers.service.DeveloperService`.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import secrets

ALGORITHM = "pbkdf2_sha256"
_SALT_BYTES = 16
# A digest of the same shape as a real one, verified against when no account
# matches — so a wrong email costs the same time as a wrong password and the
# endpoint cannot be used to enumerate registered addresses.
_DUMMY = None


def _b64(raw: bytes) -> str:
    return base64.b64encode(raw).decode("ascii")


def _derive(password: str, salt: bytes, iterations: int) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)


def hash_password(password: str, *, iterations: int) -> str:
    """Return the encoded digest of ``password``."""
    salt = secrets.token_bytes(_SALT_BYTES)
    derived = _derive(password, salt, iterations)
    return f"{ALGORITHM}${iterations}${_b64(salt)}${_b64(derived)}"


def verify_password(password: str, encoded: str) -> bool:
    """Constant-time check of ``password`` against an encoded digest."""
    try:
        algorithm, raw_iterations, salt_b64, digest_b64 = encoded.split("$")
        if algorithm != ALGORITHM:
            return False
        derived = _derive(password, base64.b64decode(salt_b64), int(raw_iterations))
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(_b64(derived), digest_b64)


def dummy_verify(password: str, *, iterations: int) -> None:
    """Burn the same work a real check would, for a non-existent account."""
    global _DUMMY
    if _DUMMY is None:
        _DUMMY = hash_password(secrets.token_urlsafe(16), iterations=iterations)
    verify_password(password, _DUMMY)
