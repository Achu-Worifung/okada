"""Shared FastAPI dependencies (pagination, provider wiring)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Query

from app.core.config import Settings, get_settings
from app.modules.tenant_settings.runtime import RuntimeSettingsDep
from app.providers.email.base import EmailSender
from app.providers.email.factory import build_email_sender
from app.providers.maps.base import GeoProvider
from app.providers.maps.factory import build_geo_provider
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


def get_geo_provider(settings: RuntimeSettingsDep) -> GeoProvider:
    # Runtime settings, not raw config: place-search scope is operator-owned.
    return build_geo_provider(settings)


def get_paystack_provider(
    settings: Annotated[Settings, Depends(get_settings)]
) -> PaystackProvider:
    return build_paystack_provider(settings)


PaginationDep = Annotated[Pagination, Depends(get_pagination)]
SmsVerifierDep = Annotated[SmsVerifier, Depends(get_sms_verifier)]
EmailSenderDep = Annotated[EmailSender, Depends(get_email_sender)]
GeoProviderDep = Annotated[GeoProvider, Depends(get_geo_provider)]
PaystackProviderDep = Annotated[PaystackProvider, Depends(get_paystack_provider)]
