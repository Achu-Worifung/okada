"""Region ORM model — a service area riders sign up to, with a rider cap."""
from __future__ import annotations

from sqlalchemy import Boolean, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.mixins import TimestampMixin, UUIDPrimaryKeyMixin
from app.core.tenancy import TenantScoped


class Region(TenantScoped, UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "regions"

    name: Mapped[str] = mapped_column(String(120), nullable=False)
    # Stable, URL/enum-friendly identifier the clients use to refer to a region.
    slug: Mapped[str] = mapped_column(String(60), unique=True, index=True, nullable=False)
    # Maximum riders this region will take. NULL means "use the platform default"
    # (config), so an operator can leave most regions on the default and only
    # override the ones that need a different ceiling.
    rider_cap: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Inactive regions are hidden from signup but keep their rider associations.
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
