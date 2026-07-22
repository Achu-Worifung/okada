"""Firebase Cloud Messaging sender.

Wraps ``firebase-admin`` behind an async, fail-soft ``send``. Firebase is imported
and initialised lazily (once per process) so the app runs with no FCM configured,
and any send error is logged and swallowed — push is never load-bearing.
"""
from __future__ import annotations

import asyncio
from functools import lru_cache
from typing import Any

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)


class FirebaseSender:
    def __init__(self, credentials_file: str | None) -> None:
        self._file = credentials_file
        self._app: Any | None = None
        self._init_failed = False

    @property
    def enabled(self) -> bool:
        return bool(self._file)

    def _ensure_app(self) -> Any | None:
        if self._app is not None or self._init_failed or not self._file:
            return self._app
        try:
            import firebase_admin
            from firebase_admin import credentials

            try:
                self._app = firebase_admin.get_app()
            except ValueError:
                self._app = firebase_admin.initialize_app(
                    credentials.Certificate(self._file)
                )
        except Exception:  # noqa: BLE001 - degrade to no-op push on any init failure
            self._init_failed = True
            logger.warning("fcm_init_failed", credentials_file=self._file)
        return self._app

    async def send(
        self,
        tokens: list[str],
        *,
        title: str,
        body: str,
        data: dict[str, str] | None = None,
        android_channel_id: str | None = None,
    ) -> None:
        if not tokens:
            return
        app = self._ensure_app()
        if app is None:
            return
        try:
            from firebase_admin import messaging

            android = (
                messaging.AndroidConfig(
                    priority="high",
                    notification=messaging.AndroidNotification(
                        channel_id=android_channel_id
                    ),
                )
                if android_channel_id
                else None
            )
            message = messaging.MulticastMessage(
                tokens=tokens,
                notification=messaging.Notification(title=title, body=body),
                data={k: str(v) for k, v in (data or {}).items()},
                android=android,
            )
            await asyncio.to_thread(
                messaging.send_each_for_multicast, message, app=app
            )
        except Exception:  # noqa: BLE001 - a push failure never breaks the caller
            logger.warning("fcm_send_failed", token_count=len(tokens))


@lru_cache
def get_firebase_sender() -> FirebaseSender:
    """Process-wide sender (Firebase initialises at most once)."""
    return FirebaseSender(get_settings().fcm_credentials_file)
