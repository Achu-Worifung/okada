"""Who is in a fleet's console, and getting them out again.

Small, and the second half is the half that matters. Adding a dispatcher is
ordinary CRUD; **removing one has to take effect now**, and that is the reason
sessions are rows rather than claims (see :mod:`app.modules.fleet.sessions`). A
dismissed dispatcher who keeps working the board until their token expires on
its own would make the whole opaque-session design decorative — so removal and
demotion both end every session the person holds, in the same transaction as the
change itself.
"""
from __future__ import annotations

import secrets
import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError
from app.modules.email.service import EmailVerificationService
from app.modules.enums import EmailAudience, FleetRole
from app.modules.fleet.models import FleetUser
from app.modules.fleet.repository import FleetUserRepository
from app.modules.fleet.schemas import _EMAIL, normalise_email
from app.modules.fleet.session_service import FleetSessionService


class MemberRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    role: FleetRole
    created_at: datetime
    last_login_at: datetime | None = None
    #: NULL until they open the confirmation link. An invited dispatcher who
    #: never did is the most common reason "I can't sign in" reaches support.
    email_verified_at: datetime | None = None


class MemberInvite(BaseModel):
    email: str = Field(max_length=255)
    role: FleetRole = FleetRole.DISPATCHER

    @field_validator("email")
    @classmethod
    def _check(cls, value: str) -> str:
        value = normalise_email(value)
        if not _EMAIL.match(value):
            raise ValueError("Enter a valid email address.")
        return value


class MemberRoleUpdate(BaseModel):
    role: FleetRole


class MemberService:
    def __init__(
        self,
        accounts: FleetUserRepository,
        sessions: FleetSessionService,
        verifications: EmailVerificationService,
    ) -> None:
        self._accounts = accounts
        self._sessions = sessions
        self._verifications = verifications

    async def list_members(self) -> list[FleetUser]:
        """Everyone in this fleet. Tenant-scoped by the request, like every
        other query — there is no way to ask about another fleet's people."""
        return await self._accounts.list_all()

    async def invite(self, payload: MemberInvite, *, company: str) -> FleetUser:
        if await self._accounts.get_by_email(payload.email) is not None:
            raise ConflictError("Someone with that email is already in this fleet.")
        account = await self._accounts.add(
            FleetUser(
                email=payload.email,
                # A placeholder nobody knows, including us: the invitee sets a
                # real one through the confirmation link. Storing a hash of
                # random bytes rather than leaving the column empty means there
                # is never a moment when an account exists with no password.
                password_hash=secrets.token_urlsafe(32),
                company=company,
                role=payload.role,
                user_id=await self._service_account_id(),
            )
        )
        await self._verifications.send_verification(
            audience=EmailAudience.FLEET,
            account_id=account.id,
            email=account.email,
            display_name=company,
            enforce_cooldown=False,
            best_effort=True,
        )
        return account

    async def set_role(
        self, member_id: uuid.UUID, role: FleetRole, *, acting_owner: FleetUser
    ) -> FleetUser:
        member = await self._get(member_id)
        if member.role is FleetRole.OWNER and role is not FleetRole.OWNER:
            await self._require_another_owner(member)
        member.role = role
        # Re-issue rather than let the old session run on: a demoted owner who
        # keeps owner reach for the rest of the week has not really been
        # demoted. They sign in again; the ladder is enforced from the row.
        await self._sessions.revoke_all_for_user(member.id)
        return member

    async def remove(
        self, member_id: uuid.UUID, *, acting_owner: FleetUser
    ) -> None:
        member = await self._get(member_id)
        if member.id == acting_owner.id:
            raise ConflictError(
                "You cannot remove yourself. Ask another owner to do it."
            )
        if member.role is FleetRole.OWNER:
            await self._require_another_owner(member)
        # Order matters only for readability — both happen in one transaction —
        # but ending the sessions is the point of the whole operation, so it is
        # written first.
        await self._sessions.revoke_all_for_user(member.id)
        await self._accounts.delete(member)

    async def _get(self, member_id: uuid.UUID) -> FleetUser:
        member = await self._accounts.get(member_id)
        if member is None:
            # Another fleet's member is already invisible here, so this is a
            # 404 for both "no such person" and "not your person" — confirming
            # the difference is itself the leak.
            raise NotFoundError("That person is not in this fleet.")
        return member

    async def _require_another_owner(self, member: FleetUser) -> None:
        """A fleet must never be able to lock itself out of its own console.

        Recovering from it needs impersonation, which means a support ticket and
        us reading their data — a bad outcome for a mis-click.
        """
        owners = [
            m
            for m in await self._accounts.list_all()
            if m.role is FleetRole.OWNER and m.id != member.id
        ]
        if not owners:
            raise ForbiddenError(
                "This is the fleet's only owner. Make someone else an owner first."
            )

    async def _service_account_id(self) -> uuid.UUID:
        """The partner identity this fleet's deliveries are booked against.

        Shared with whoever registered the fleet rather than minted per person:
        it identifies the *fleet*, and a second one would split the fleet's jobs
        across two senders for no reason anybody could see in the console.
        """
        existing = await self._accounts.list_all()
        if not existing:
            raise ConflictError("This fleet has no owner account yet.")
        return existing[0].user_id
