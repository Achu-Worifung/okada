"""Console session tokens — opaque, revocable, and self-routing.

A fleet operator's browser holds one of these. It is a random string with no
readable claims, backed by a row we can revoke; the JWT it replaces was
thirty-day, non-revocable and carried the tenant, user and role to anyone who
copied it out.

**The token names its own tenant, and that is the point.** Finding a session by
its hash has the same awkward shape as finding an API key: you cannot scope the
lookup to a fleet until you know which fleet, and the row that tells you is the
one you are looking for. ``api_keys`` and ``email_verifications`` solve that by
sitting outside row-level security — and the note on ``RLS_EXEMPT_TABLES`` says a
third table taking that exemption is the signal to stop and find a better answer.

So the tenant travels in the token:

    fs_<base32 tenant>_<random>

The first half is parsed and bound *before* the query, which makes the lookup an
ordinary tenant-scoped read that a policy protects like any other. The second
half is the only thing that authenticates. A forged or mistyped tenant segment
does not widen anything — it narrows the search to a fleet the session is not in,
and finds nothing. It is a routing hint, never a credential.
"""
from __future__ import annotations

import base64
import hashlib
import secrets
import uuid

_TOKEN_BYTES = 32  # 256 bits in the half that actually authenticates
PREFIX_LEN = 14  # enough to recognise a session in a list, not to reconstruct it
_SCHEME = "fs"


def _encode_tenant(tenant_id: uuid.UUID) -> str:
    """A tenant id as 26 lowercase base32 characters, no padding."""
    return base64.b32encode(tenant_id.bytes).decode("ascii").rstrip("=").lower()


def _decode_tenant(encoded: str) -> uuid.UUID | None:
    try:
        padded = encoded.upper() + "=" * (-len(encoded) % 8)
        return uuid.UUID(bytes=base64.b32decode(padded))
    except (ValueError, TypeError):
        return None


def generate_tenant_token(tenant_id: uuid.UUID, scheme: str) -> str:
    """A random credential that carries the fleet it belongs to.

    Shared by console sessions and the board's socket tickets, because both hit
    exactly the same problem: the lookup has to be scoped to a fleet before the
    row that names the fleet has been found.
    """
    return f"{scheme}_{_encode_tenant(tenant_id)}_{secrets.token_urlsafe(_TOKEN_BYTES)}"


def tenant_from_prefixed(raw: str, scheme: str) -> uuid.UUID | None:
    """The fleet a ``scheme``-prefixed token claims, or None if it is not one.

    Claims, not proves. Nothing is authorised by this — it decides which fleet
    to search, and a wrong answer finds nothing.
    """
    # maxsplit=2, and the 2 matters: ``token_urlsafe`` draws from an alphabet
    # that includes "_", so the random half routinely contains underscores. A
    # plain ``split("_")`` returns four or more parts for roughly a third of all
    # tokens and rejects them — an authentication failure that looks random,
    # clears on retry, and is nearly impossible to reproduce deliberately.
    parts = raw.split("_", 2)
    if len(parts) != 3 or parts[0] != scheme:
        return None
    return _decode_tenant(parts[1])


def generate_session_token(tenant_id: uuid.UUID) -> tuple[str, str]:
    """Return ``(raw_token, prefix)``. The raw token is shown once, to the browser."""
    raw = generate_tenant_token(tenant_id, _SCHEME)
    return raw, raw[:PREFIX_LEN]


def hash_session_token(raw: str) -> str:
    """SHA-256 hex digest — what is stored, and what a lookup compares against.

    The raw token is never written down. A database dump is then a list of
    hashes, which cannot be replayed against this API.
    """
    return hashlib.sha256(raw.encode()).hexdigest()


def tenant_from_token(raw: str) -> uuid.UUID | None:
    """The fleet a console session token claims to belong to."""
    return tenant_from_prefixed(raw, _SCHEME)
