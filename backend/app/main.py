"""FastAPI application factory.

Wires configuration, logging, CORS, exception handlers and the versioned API
router. Import ``app`` for ASGI servers (``uvicorn app.main:app``).
"""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

# Ensure all models are imported so metadata is complete at runtime.
import app.models  # noqa: F401,E402  (import side effect)
from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.database import engine
from app.core.exceptions import (
    ServerErrorEnvelopeMiddleware,
    register_exception_handlers,
)
from app.core.logging import configure_logging, get_logger
from app.core.storage import build_file_storage


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings = get_settings()
    configure_logging(debug=settings.debug)

    # Resolve the upload store now, so a production process with nowhere durable
    # to put files dies here instead of accepting its first rider document and
    # quietly dropping it. Constructing the backend touches no network, so this
    # checks configuration without making start-up depend on Azure being up.
    storage = build_file_storage(settings)

    # Row-level security is the guarantee that a bug in the application layer
    # returns zero rows instead of another fleet's rows — but a superuser, or a
    # role holding BYPASSRLS, ignores every policy silently. That failure looks
    # exactly like everything working, right up until it does not, so it is
    # checked at boot next to the storage check rather than trusted to a
    # deployment document.
    await _assert_rls_is_enforceable(settings)

    get_logger(__name__).info(
        "startup", app=settings.app_name, environment=settings.environment,
        providers_live=settings.providers_live,
        storage=type(storage).__name__,
    )
    yield


async def _assert_rls_is_enforceable(settings) -> None:
    """Refuse to serve production as a role that bypasses tenant isolation.

    ``FORCE ROW LEVEL SECURITY`` binds the table owner to its own policies, so
    connecting as the owner is fine. Superusers and ``BYPASSRLS`` roles are not:
    for them every policy is a no-op and the isolation this platform sells is
    decoration.

    Outside production this warns rather than dies — a local database is
    routinely a superuser, and refusing to start would make the app unrunnable
    for the developer who most needs to see the warning.
    """
    log = get_logger(__name__)
    if not settings.database_url.startswith("postgresql"):
        return
    try:
        async with engine.connect() as connection:
            row = (
                await connection.execute(
                    text(
                        "SELECT rolsuper, rolbypassrls FROM pg_roles "
                        "WHERE rolname = current_user"
                    )
                )
            ).first()
    except Exception:  # noqa: BLE001 - never let the check itself take the app down
        log.warning("rls_role_check_failed")
        return

    if row is None:
        return
    is_super, bypasses = bool(row[0]), bool(row[1])
    if not (is_super or bypasses):
        return

    message = (
        "The database role this app connects as bypasses row-level security "
        "(superuser or BYPASSRLS). Tenant isolation is not being enforced."
    )
    if settings.is_production:
        raise RuntimeError(
            message + " Refusing to start. Connect as a role with neither "
            "attribute — it does not need to be a non-owner, because the "
            "policies are FORCEd."
        )
    log.warning("rls_not_enforced", superuser=is_super, bypassrls=bypasses)


def create_app() -> FastAPI:
    settings = get_settings()

    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        description="Fleet OS — dispatch, tracking and proof of delivery for "
        "licensed delivery fleets.",
        lifespan=lifespan,
        # The interactive docs are a development tool. In production they are an
        # unauthenticated map of every endpoint, its parameters and its error
        # shapes, served to anyone who asks.
        docs_url=None if settings.is_production else "/docs",
        redoc_url=None if settings.is_production else "/redoc",
        openapi_url=None if settings.is_production else "/openapi.json",
    )

    # Added first, so it ends up *inside* CORSMiddleware: the last middleware
    # added is the outermost one, and a 500 has to pass back out through CORS
    # for a browser to be allowed to read it.
    app.add_middleware(ServerErrorEnvelopeMiddleware)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        # Flutter web dev servers bind a random localhost port each run, so we
        # reflect any localhost/127.0.0.1 origin in non-production environments
        # rather than pin the port in CORS_ORIGINS.
        allow_origin_regex=(
            None if settings.is_production else r"http://(localhost|127\.0\.0\.1):\d+"
        ),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    register_exception_handlers(app)

    @app.get("/health", tags=["meta"])
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    app.include_router(api_router, prefix=settings.api_v1_prefix)
    return app


app = create_app()
