"""Short-lived tickets that authorise one console WebSocket.

A browser cannot set an ``Authorization`` header on a WebSocket, so the
credential has to travel in the URL — and a URL is the worst place in the system
to put one. It lands in the browser's history, in every proxy and load-balancer
access log along the way, and in the ``Referer`` of anything the page opens next.
Putting a seven-day session token there would undo the whole reason sessions are
opaque and revocable.

So the session token never appears in a URL. The console spends it once, over
HTTPS with a header, to mint a ticket worth almost nothing: it lives for a
minute, authorises exactly one connection, and names one already-authenticated
person. A ticket found in a log afterwards is already dead.

Stored like every other credential here — the digest, never the value (see
:mod:`app.modules.api_keys.security` and :mod:`app.modules.fleet.sessions`) —
under a tenant-prefixed Redis key, and shaped like a session token:

    ft_<base32 tenant>_<random>

The tenant segment is load-bearing rather than decorative. A WebSocket handshake
arrives with **no tenant bound**, so without it the lookup would go to the
founding fleet's namespace — and every other fleet's board would fail to connect
in the most confusing way available: correct credentials, silent refusal, and
only for some customers.
"""
from __future__ import annotations

import hashlib
import uuid

from redis.asyncio import Redis

from app.core.tenancy import bind_tenant, tenant_key
from app.modules.fleet.sessions import generate_tenant_token, tenant_from_prefixed

#: Long enough to open a socket on a slow Ghanaian mobile connection, short
#: enough that a leaked ticket is a non-event.
TICKET_TTL_S = 60

_SCHEME = "ft"


def _key(digest: str) -> str:
    return tenant_key("fleet_ticket", digest)


def _digest(ticket: str) -> str:
    return hashlib.sha256(ticket.encode()).hexdigest()


class WsTicketStore:
    def __init__(self, redis: Redis) -> None:
        self._redis = redis

    async def mint(
        self, tenant_id: uuid.UUID, fleet_user_id: uuid.UUID
    ) -> tuple[str, int]:
        """Issue a ticket for one connection. Returns it and its lifetime."""
        ticket = generate_tenant_token(tenant_id, _SCHEME)
        await self._redis.set(
            _key(_digest(ticket)), str(fleet_user_id), ex=TICKET_TTL_S
        )
        return ticket, TICKET_TTL_S

    async def spend(self, ticket: str) -> uuid.UUID | None:
        """Redeem a ticket, or None if it is unknown, spent or expired.

        Binds the tenant from the ticket before looking, exactly as a session
        token does and for exactly the same reason.

        ``GETDEL`` rather than a read followed by a delete: two connections
        racing the same ticket would otherwise both find it there and both be
        let in. Single-use has to be atomic to mean anything.
        """
        tenant_id = tenant_from_prefixed(ticket, _SCHEME)
        if tenant_id is None:
            return None
        bind_tenant(tenant_id)
        value = await self._redis.getdel(_key(_digest(ticket)))
        if not value:
            return None
        try:
            return uuid.UUID(value)
        except ValueError:
            return None
