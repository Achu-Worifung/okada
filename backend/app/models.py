"""Aggregated model imports.

Importing this module ensures every ORM class is registered on
``Base.metadata`` — used by Alembic autogenerate and by test setup that calls
``Base.metadata.create_all``.
"""
from __future__ import annotations

from app.core.database import Base
from app.modules.api_keys.models import ApiKey
from app.modules.calls.models import CallEvent, CallSession
from app.modules.deliveries.models import Delivery, DeliveryEvent, DeliveryStop
from app.modules.demand.models import DemandCell
from app.modules.developers.models import DeveloperAccount
from app.modules.disputes.models import RiderDispute
from app.modules.email.models import EmailVerification
from app.modules.notifications.models import Announcement, DeviceToken, Notification
from app.modules.orders.models import Order, OrderEvent, OrderItem
from app.modules.payment_methods.models import SavedPaymentMethod
from app.modules.payments.models import Payment
from app.modules.payouts.models import Payout
from app.modules.places.models import SavedPlace
from app.modules.platform.models import PlatformSettings
from app.modules.regions.models import Region
from app.modules.reviews.models import StoreReview
from app.modules.riders.models import Rider, RiderShift
from app.modules.sellers.models import SellerAccount
from app.modules.stores.models import Store, StoreItem
from app.modules.users.models import User, UserModerationEvent
from app.modules.verification.models import RiderDocument
from app.modules.waitlist.models import WaitlistEntry

__all__ = [
    "Base",
    "ApiKey",
    "DeveloperAccount",
    "EmailVerification",
    "RiderDispute",
    "User",
    "UserModerationEvent",
    "SavedPlace",
    "Delivery",
    "DeliveryEvent",
    "DeliveryStop",
    "DemandCell",
    "PlatformSettings",
    "Region",
    "Rider",
    "RiderShift",
    "Payment",
    "SavedPaymentMethod",
    "Payout",
    "SellerAccount",
    "Store",
    "StoreItem",
    "StoreReview",
    "Order",
    "OrderItem",
    "OrderEvent",
    "Announcement",
    "DeviceToken",
    "Notification",
    "RiderDocument",
    "CallSession",
    "CallEvent",
    "WaitlistEntry",
]
