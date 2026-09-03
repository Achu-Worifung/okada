"""Aggregates every feature router under the versioned ``/api/v1`` prefix."""
from __future__ import annotations

from fastapi import APIRouter

from app.core.config import get_settings
from app.modules.admin.router import router as admin_router
from app.modules.api_keys.admin_router import admin_router as api_keys_admin_router
from app.modules.api_keys.partner_router import router as partner_router
from app.modules.auth.router import router as auth_router
from app.modules.calls.router import router as calls_router
from app.modules.deliveries.router import router as deliveries_router
from app.modules.demand.router import router as demand_router
from app.modules.disputes.router import router as disputes_router
from app.modules.fleet.console_router import router as fleet_console_router
from app.modules.fleet.router import router as fleet_router
from app.modules.fleet.ws_router import router as fleet_ws_router
from app.modules.notifications.router import inbox_router
from app.modules.notifications.router import router as notifications_router
from app.modules.payment_methods.router import router as payment_methods_router
from app.modules.payments.router import router as payments_router
from app.modules.payments.webhook import router as payments_webhook_router
from app.modules.places.router import router as places_router
from app.modules.pricing.router import router as pricing_router
from app.modules.regions.router import router as regions_router
from app.modules.riders.router import router as riders_router
from app.modules.tenants.public_router import router as public_router
from app.modules.tracking.router import router as tracking_router
from app.modules.users.router import router as users_router
from app.modules.verification.router import admin_router as verification_admin_router
from app.modules.verification.router import router as verification_router

api_router = APIRouter()
api_router.include_router(auth_router)
api_router.include_router(users_router)
api_router.include_router(places_router)
api_router.include_router(pricing_router)
api_router.include_router(deliveries_router)
api_router.include_router(disputes_router)
api_router.include_router(calls_router)
api_router.include_router(riders_router)
api_router.include_router(regions_router)
api_router.include_router(demand_router)
api_router.include_router(tracking_router)
api_router.include_router(notifications_router)
api_router.include_router(inbox_router)
api_router.include_router(verification_router)
api_router.include_router(verification_admin_router)
api_router.include_router(partner_router)
api_router.include_router(fleet_router)
api_router.include_router(fleet_console_router)
# Its own router because a WebSocket handshake cannot satisfy the console
# router's session dependency — see app/modules/fleet/ws_router.py.
api_router.include_router(fleet_ws_router)
api_router.include_router(api_keys_admin_router)
# Unauthenticated by necessity: a console sign-in page and a public tracking
# link both wear a fleet's branding before anyone has a session.
api_router.include_router(public_router)
api_router.include_router(admin_router)

# Platform-collected payments stay out of the app entirely unless explicitly
# switched on. Registering these routers is what puts us in the money path, so
# the flag gates registration rather than the handlers: an endpoint that does
# not exist cannot be reached by a mistake in an auth check. See
# ``Settings.feature_platform_payments``.
if get_settings().feature_platform_payments:
    api_router.include_router(payments_router)
    api_router.include_router(payment_methods_router)
    api_router.include_router(payments_webhook_router)
