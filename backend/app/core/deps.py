"""Shared FastAPI dependencies (pagination, provider wiring)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Query

from app.core.config import Settings, get_settings
from app.core.security import DbSession
from app.modules.tenant_settings.runtime import RuntimeSettingsDep
from app.providers.email.base import EmailSender
from app.providers.email.factory import build_email_sender
from app.providers.maps.base import GeoProvider
from app.providers.maps.factory import build_cascade
from app.providers.payments_paystack.base import PaystackProvider
from app.providers.payments_paystack.factory import build_paystack_provider
from app.providers.sms.base import SmsVerifier
from app.providers.sms.factory import build_sms_verifier


@dataclass(slots=True)
class Pagination:
    limit: int
    offset: int


def get_pagination(
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Pagination:
    return Pagination(limit=limit, offset=offset)


def get_sms_verifier(settings: Annotated[Settings, Depends(get_settings)]) -> SmsVerifier:
    return build_sms_verifier(settings)


def get_email_sender(
    settings: Annotated[Settings, Depends(get_settings)]
) -> EmailSender:
    return build_email_sender(settings)


def get_geo_provider(settings: RuntimeSettingsDep, session: DbSession) -> GeoProvider:
    """This fleet's geocoder, wrapped in the cascade that avoids paying for it.

    Runtime settings, not raw config: place-search scope *and* provider
    credentials are per-fleet. The session is what lets the free steps — the
    fleet's address book and its geocode cache — participate, which is where
    most of the saving actually comes from.
    """
    return build_cascade(settings, session)


def get_paystack_provider(
    settings: Annotated[Settings, Depends(get_settings)]
) -> PaystackProvider:
    return build_paystack_provider(settings)


PaginationDep = Annotated[Pagination, Depends(get_pagination)]
SmsVerifierDep = Annotated[SmsVerifier, Depends(get_sms_verifier)]
EmailSenderDep = Annotated[EmailSender, Depends(get_email_sender)]
GeoProviderDep = Annotated[GeoProvider, Depends(get_geo_provider)]
PaystackProviderDep = Annotated[PaystackProvider, Depends(get_paystack_provider)]
