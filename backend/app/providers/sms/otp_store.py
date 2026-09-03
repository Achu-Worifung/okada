"""Where a login code lives between being texted and being typed.

Twilio Verify kept these for us. A plain SMS aggregator does not, so swapping to
one (see :mod:`app.providers.sms.arkesel`) means owning the code's whole life:
mint it, remember it briefly, spend it once.

Redis rather than Postgres because a login code is the definition of ephemeral —
five minutes, then worthless — and giving it a TTL is one keyword here against a
table plus a sweeper there.

Deliberately **not** tenant-namespaced, unlike every other key in this codebase.
A phone number arrives at the login endpoint before any fleet is known; that is
the whole shape of the OTP problem (risk D5), and scoping the key to a tenant we
have not resolved yet would mean writing under one fleet and reading under
another. The code is a proof of phone ownership, which is not a tenant-scoped
fact. Which *fleet* that phone then signs into is decided afterwards, by the
fleet code on the request.
"""
from __future__ import annotations

import hashlib
import hmac
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from redis.asyncio import Redis

#: Long enough to read a text and type six digits on a slow handset; short
#: enough that a stolen phone is not a standing key to somebody's account.
CODE_TTL_S = 300


def _key(phone: str) -> str:
    return f"otp:{phone}"


class OtpCodeStore:
    def __init__(self, redis: Redis) -> None:
        self._redis = redis

    async def put(self, phone: str, code: str) -> None:
        """Remember the code just texted, replacing any earlier one.

        Replacing matters: asking for a second code must invalidate the first,
        or every resend widens the window instead of refreshing it.
        """
        await self._redis.set(_key(phone), _digest(code), ex=CODE_TTL_S)

    async def spend(self, phone: str, code: str) -> bool:
        """Check a code and consume it. False for wrong, expired or already used.

        Single-use, and that is the point of consuming on success rather than
        letting it age out: a code read over someone's shoulder is worthless the
        moment its owner has used it.

        Compared in constant time against a digest. The digest is not really
        protecting a secret from a database dump — it lives five minutes — but a
        timing-safe comparison against a stored hash is the cheap habit, and the
        expensive habit to acquire later.
        """
        stored = await self._redis.get(_key(phone))
        if stored is None:
            return False
        if not hmac.compare_digest(stored, _digest(code)):
            return False
        await self._redis.delete(_key(phone))
        return True


def _digest(code: str) -> str:
    return hashlib.sha256(code.encode()).hexdigest()
