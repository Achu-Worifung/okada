"""Aggregated model imports.

Importing this module ensures every ORM class is registered on
``Base.metadata`` — used by Alembic autogenerate and by test setup that calls
``Base.metadata.create_all``.
"""
from __future__ import annotations

from app.core.database import Base
from app.modules.api_keys.models import ApiKey
from app.modules.billing.models import Invoice, PaymentReceived
from app.modules.calls.models import CallEvent, CallSession
from app.modules.deliveries.models import Delivery, DeliveryEvent, DeliveryStop
from app.modules.demand.models import DemandCell
from app.modules.disputes.models import RiderDispute
from app.modules.email.models import EmailVerification
from app.modules.fleet.models import FleetSession, FleetUser
from app.modules.metering.models import GeocodeCache, UsageEvent
from app.modules.notifications.models import Announcement, DeviceToken, Notification
from app.modules.payment_methods.models import SavedPaymentMethod
from app.modules.payments.models import Payment
from app.modules.places.models import SavedPlace
from app.modules.regions.models import Region
from app.modules.riders.models import Rider, RiderShift
from app.modules.tenant_settings.models import TenantSettings
from app.modules.tenants.impersonation import ImpersonationSession
from app.modules.tenants.models import Plan, Tenant
from app.modules.users.models import User, UserModerationEvent
from app.modules.verification.models import RiderDocument

__all__ = [
    "Base",
    "Tenant",
    "FleetSession",
    "ImpersonationSession",
    "Plan",
    "ApiKey",
    "FleetUser",
    "EmailVerification",
    "RiderDispute",
    "User",
    "UserModerationEvent",
    "SavedPlace",
    "Delivery",
    "DeliveryEvent",
    "DeliveryStop",
    "DemandCell",
    "TenantSettings",
    "Region",
    "Rider",
    "RiderShift",
    "Payment",
    "SavedPaymentMethod",
    "Announcement",
    "DeviceToken",
    "Notification",
    "GeocodeCache",
    "Invoice",
    "PaymentReceived",
    "UsageEvent",
    "RiderDocument",
    "CallSession",
    "CallEvent",
]
