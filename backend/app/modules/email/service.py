"""Issuing, sending and consuming email-address verifications.

This module owns the *token* rules — how long a link lives, that it can be used
once, that issuing a new one retires the old — and the sending. It deliberately
does not own the accounts: flipping ``email_verified_at`` belongs to whichever
portal service owns that table, so each portal's flow stays
independent and this stays a leaf.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode

from app.core.config import Settings
from app.core.exceptions import (
    NotFoundError,
    ProviderError,
    RateLimitedError,
    ValidationError,
)
from app.core.logging import get_logger
from app.core.tenancy import bind_tenant, bypass_tenant_scope
from app.modules.email import templates
from app.modules.email.models import EmailVerification
from app.modules.email.repository import EmailVerificationRepository
from app.modules.email.security import generate_token, hash_token
from app.modules.enums import EmailAudience
from app.providers.email.base import EmailMessage, EmailSender

logger = get_logger(__name__)

_INVALID = (
    "That confirmation link isn't valid. Ask for a new one from your dashboard."
)


@dataclass(frozen=True, slots=True)
class ConsumedToken:
    """What a presented link resolved to."""

    account_id: uuid.UUID
    #: The address the token was issued for — not necessarily the account's
    #: address *now*, which is exactly why the caller re-checks it.
    email: str
    #: True when the link had already been spent (a second click, a mail client
    #: that pre-fetched it, or a link superseded by a newer one). Not an error on
    #: its own: the caller knows whether the account ended up verified.
    already_used: bool


class EmailVerificationService:
    def __init__(
        self,
        *,
        tokens: EmailVerificationRepository,
        sender: EmailSender,
        settings: Settings,
    ) -> None:
        self._tokens = tokens
        self._sender = sender
        self._settings = settings

    # -- issuing ----------------------------------------------------------

    async def send_verification(
        self,
        *,
        audience: EmailAudience,
        account_id: uuid.UUID,
        email: str,
        display_name: str,
        enforce_cooldown: bool = True,
        best_effort: bool = False,
    ) -> None:
        """Mint a link and mail it.

        ``best_effort`` is what signup passes: a Resend outage must not cost
        someone the account they just created, so the failure is logged and the
        registration stands — they can ask for the link again from the dashboard.
        An explicit "send it again" passes the default and *does* raise, because
        there the send is the whole request and silence would be a lie.
        """
        raw = await self._issue_token(
            audience, account_id, email, enforce_cooldown=enforce_cooldown
        )
        message = self._verification_message(
            audience=audience,
            to=email,
            display_name=display_name,
            verify_url=self._verify_url(audience, raw),
        )
        await self._deliver(message, best_effort=best_effort)

    async def send_password_reset(
        self,
        *,
        account_id: uuid.UUID,
        email: str,
        display_name: str,
        console_base_url: str,
        enforce_cooldown: bool = True,
    ) -> None:
        """Mint a reset link on the fleet's own console host and mail it.

        Always best-effort at delivery: whether an address has an account is
        exactly what must never be observable from whether this call raises —
        see ``FleetUserService.request_password_reset``, the only caller.

        The link has to land back on the fleet's own subdomain, not this
        module's own site base: the session a confirmed reset creates carries
        a ``__Host-`` cookie with no ``Domain`` attribute, so it can only ever
        be set from, and is only ever useful on, that one host.
        """
        raw = await self._issue_token(
            EmailAudience.FLEET_PASSWORD_RESET,
            account_id,
            email,
            enforce_cooldown=enforce_cooldown,
        )
        message = templates.reset_fleet_password(
            to=email,
            company=display_name,
            reset_url=self._reset_url(console_base_url, raw),
            ttl_hours=self._ttl_hours,
        )
        await self._deliver(message, best_effort=True)

    async def _issue_token(
        self,
        audience: EmailAudience,
        account_id: uuid.UUID,
        email: str,
        *,
        enforce_cooldown: bool,
    ) -> str:
        """Mint one token, retiring whatever this account still had outstanding
        for this same audience, and return it raw (the only time it exists)."""
        now = datetime.now(UTC)
        if enforce_cooldown:
            self._check_cooldown(
                await self._tokens.latest_for_account(audience, account_id), now
            )

        await self._tokens.invalidate_outstanding(audience, account_id, now=now)

        raw = generate_token()
        await self._tokens.add(
            EmailVerification(
                audience=audience,
                account_id=account_id,
                email=email,
                token_hash=hash_token(raw),
                expires_at=now + timedelta(hours=self._ttl_hours),
            )
        )
        return raw

    def _check_cooldown(
        self, latest: EmailVerification | None, now: datetime
    ) -> None:
        cooldown = self._settings.email_verification_resend_cooldown_s
        if latest is None or cooldown <= 0:
            return
        issued = latest.created_at
        if issued.tzinfo is None:  # SQLite hands back naive datetimes
            issued = issued.replace(tzinfo=UTC)
        elapsed = (now - issued).total_seconds()
        if elapsed < cooldown:
            wait = int(cooldown - elapsed) or 1
            raise RateLimitedError(
                f"We just sent a link — check your inbox, or try again in "
                f"{wait} seconds.",
                retry_after=wait,
            )

    # -- consuming --------------------------------------------------------

    async def consume(self, audience: EmailAudience, raw_token: str) -> ConsumedToken:
        """Resolve and spend a presented token.

        Raises for anything that can never verify (unknown, wrong audience,
        expired). A token that was already spent comes back flagged rather than
        raised: whether that is success or "ask for a new link" depends on
        whether the account is verified, which only the caller knows.
        """
        # Read across tenants on purpose. A confirmation link is opened by a
        # browser with no session, routinely on a different device from the one
        # that signed up, so there is nothing to say which fleet it belongs to
        # until the row is found. ``email_verifications`` is exempt from
        # row-level security for this reason — see ``RLS_EXEMPT_TABLES``.
        with bypass_tenant_scope():
            token = await self._tokens.get_by_token_hash(hash_token(raw_token.strip()))
        if token is not None:
            bind_tenant(token.tenant_id)
        if token is None or token.audience is not audience:
            # Wrong audience is deliberately indistinguishable from unknown: a
            # another audience's link presented at this endpoint should not
            # confirm that a fleet account exists.
            raise NotFoundError(_INVALID)

        if token.consumed_at is not None:
            return ConsumedToken(
                account_id=token.account_id, email=token.email, already_used=True
            )

        expires = token.expires_at
        if expires.tzinfo is None:
            expires = expires.replace(tzinfo=UTC)
        if expires <= datetime.now(UTC):
            raise ValidationError(
                "That confirmation link has expired. Ask for a new one from "
                "your dashboard."
            )

        token.consumed_at = datetime.now(UTC)
        await self._tokens.session.flush()
        return ConsumedToken(
            account_id=token.account_id, email=token.email, already_used=False
        )

    # -- the "you're in" mail ---------------------------------------------

    async def send_verified_notice(
        self, *, audience: EmailAudience, email: str, display_name: str
    ) -> None:
        """Confirm in writing that the address now belongs to a live account.

        Always best-effort: the account is already verified by the time this is
        sent, and failing the request would tell the user the opposite.
        """
        console = f"{self._web_base}/developers/dashboard/"
        message = templates.developer_verified(
            to=email, company=display_name, console_url=console
        )
        await self._deliver(message, best_effort=True)

    # -- internals --------------------------------------------------------

    def _verification_message(
        self,
        *,
        audience: EmailAudience,
        to: str,
        display_name: str,
        verify_url: str,
    ) -> EmailMessage:
        return templates.verify_developer_email(
            to=to,
            company=display_name,
            verify_url=verify_url,
            ttl_hours=self._ttl_hours,
        )

    async def _deliver(self, message: EmailMessage, *, best_effort: bool) -> None:
        try:
            await self._sender.send(message)
        except ProviderError:
            if not best_effort:
                raise
            logger.warning(
                "email_send_failed", to=message.to, subject=message.subject
            )

    def _verify_url(self, audience: EmailAudience, raw_token: str) -> str:
        query = urlencode({"token": raw_token, "audience": audience.value})
        # Trailing slash: the site is a static export built with
        # `trailingSlash: true`, so /verify-email without one is a redirect at
        # best and a 404 on a host that doesn't add it.
        return f"{self._web_base}/verify-email/?{query}"

    def _reset_url(self, console_base_url: str, raw_token: str) -> str:
        query = urlencode(
            {"token": raw_token, "audience": EmailAudience.FLEET_PASSWORD_RESET.value}
        )
        return f"{console_base_url}/console/reset-password/?{query}"

    @property
    def _web_base(self) -> str:
        return self._settings.web_base_url.rstrip("/")

    @property
    def _ttl_hours(self) -> int:
        return self._settings.email_verification_ttl_hours
