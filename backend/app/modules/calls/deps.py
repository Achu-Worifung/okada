"""FastAPI dependencies for the calls module."""
from __future__ import annotations

from typing import Annotated

from fastapi import Depends

from app.core.config import Settings, get_settings
from app.core.security import DbSession
from app.modules.calls.factory import build_call_service
from app.modules.calls.service import CallService


def get_call_service(
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> CallService:
    return build_call_service(session, settings)


CallServiceDep = Annotated[CallService, Depends(get_call_service)]
