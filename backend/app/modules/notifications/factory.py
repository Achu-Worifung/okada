"""Build a Notifier for a request/task — real FCM when configured, else no-op."""
from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.modules.notifications.base import Notifier, NullNotifier
from app.modules.notifications.fcm import get_firebase_sender
from app.modules.notifications.repository import DeviceTokenRepository
from app.modules.notifications.service import NotificationService


def build_notifier(session: AsyncSession, settings: Settings) -> Notifier:
    # Same gate as every other provider factory: PROVIDERS_LIVE=false keeps
    # the suite (and dev without Firebase) fully offline.
    if not (settings.providers_live and settings.fcm_credentials_file):
        return NullNotifier()
    return NotificationService(DeviceTokenRepository(session), get_firebase_sender())
