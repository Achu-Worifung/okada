"""Aggregates every feature router under the versioned ``/api/v1`` prefix."""
from __future__ import annotations

from fastapi import APIRouter

from app.modules.admin.router import router as admin_router
from app.modules.api_keys.admin_router import admin_router as api_keys_admin_router
from app.modules.api_keys.partner_router import router as partner_router
from app.modules.auth.router import router as auth_router
from app.modules.calls.router import router as calls_router
from app.modules.deliveries.router import router as deliveries_router
from app.modules.demand.router import router as demand_router
from app.modules.developers.router import router as developers_router
from app.modules.discovery.router import router as discovery_router
from app.modules.disputes.router import router as disputes_router
from app.modules.notifications.router import inbox_router
from app.modules.notifications.router import router as notifications_router
from app.modules.orders.router import router as orders_router
from app.modules.orders.router import seller_router as orders_seller_router
from app.modules.payment_methods.router import router as payment_methods_router
from app.modules.payments.router import router as payments_router
from app.modules.payments.webhook import router as payments_webhook_router
from app.modules.payouts.router import router as payouts_router
from app.modules.places.router import router as places_router
from app.modules.pricing.router import router as pricing_router
from app.modules.regions.router import router as regions_router
from app.modules.reviews.router import admin_router as reviews_admin_router
from app.modules.reviews.router import router as reviews_router
from app.modules.riders.router import router as riders_router
from app.modules.sellers.admin_router import admin_router as sellers_admin_router
from app.modules.sellers.router import router as sellers_router
from app.modules.stores.router import router as stores_router
from app.modules.stores.router import seller_router as stores_seller_router
from app.modules.tracking.router import router as tracking_router
from app.modules.users.router import router as users_router
from app.modules.verification.router import admin_router as verification_admin_router
from app.modules.verification.router import router as verification_router
from app.modules.waitlist.router import router as waitlist_router

api_router = APIRouter()
api_router.include_router(auth_router)
api_router.include_router(users_router)
api_router.include_router(places_router)
api_router.include_router(pricing_router)
api_router.include_router(deliveries_router)
api_router.include_router(disputes_router)
api_router.include_router(calls_router)
api_router.include_router(payments_router)
api_router.include_router(payment_methods_router)
api_router.include_router(payments_webhook_router)
api_router.include_router(riders_router)
api_router.include_router(regions_router)
api_router.include_router(demand_router)
api_router.include_router(payouts_router)
api_router.include_router(tracking_router)
api_router.include_router(notifications_router)
api_router.include_router(inbox_router)
api_router.include_router(verification_router)
api_router.include_router(verification_admin_router)
api_router.include_router(partner_router)
api_router.include_router(developers_router)
api_router.include_router(api_keys_admin_router)
api_router.include_router(admin_router)
# Marketplace: seller portal + store/catalog + orders. The seller-scoped store,
# catalog and order routes share the /seller prefix with the seller auth router.
api_router.include_router(sellers_router)
api_router.include_router(sellers_admin_router)
api_router.include_router(stores_seller_router)
api_router.include_router(orders_seller_router)
api_router.include_router(stores_router)
api_router.include_router(orders_router)
api_router.include_router(discovery_router)
api_router.include_router(reviews_router)
api_router.include_router(reviews_admin_router)
# Public, unauthenticated: the marketing site's pre-launch signup form.
api_router.include_router(waitlist_router)
