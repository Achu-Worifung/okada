"""Dependencies for the admin console."""
from __future__ import annotations

from typing import Annotated

from fastapi import Depends

from app.core.security import DbSession
from app.modules.admin.repository import AdminRepository
from app.modules.admin.service import AdminService
from app.modules.riders.repository import RiderRepository


def get_admin_service(session: DbSession) -> AdminService:
    return AdminService(AdminRepository(session), RiderRepository(session))


AdminServiceDep = Annotated[AdminService, Depends(get_admin_service)]
