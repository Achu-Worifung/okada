"""FastAPI application factory.

Wires configuration, logging, CORS, exception handlers and the versioned API
router. Import ``app`` for ASGI servers (``uvicorn app.main:app``).
"""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

# Ensure all models are imported so metadata is complete at runtime.
import app.models  # noqa: F401,E402  (import side effect)
from app.api.v1.router import api_router
from app.core.config import get_settings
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

    get_logger(__name__).info(
        "startup", app=settings.app_name, environment=settings.environment,
        providers_live=settings.providers_live,
        storage=type(storage).__name__,
    )
    yield


def create_app() -> FastAPI:
    settings = get_settings()

    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        description="OkadaDrop — peer-to-peer package delivery API.",
        lifespan=lifespan,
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
