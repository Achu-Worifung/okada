"""Application exception hierarchy and centralized error handling.

Every error returned by the API uses a single envelope::

    {"error": {"code": "not_found", "message": "...", "details": {...}}}

Services raise :class:`AppError` subclasses; handlers translate them (and
unexpected errors) into this envelope. Routers never build error responses.
"""
from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.logging import get_logger

logger = get_logger(__name__)


class AppError(Exception):
    """Base class for all expected, domain-level errors."""

    status_code: int = status.HTTP_400_BAD_REQUEST
    code: str = "bad_request"

    def __init__(
        self,
        message: str | None = None,
        *,
        details: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        self.message = message or self.__class__.__name__
        self.details = details or {}
        # Optional response headers (e.g. Retry-After on a 429). Most errors
        # carry none; the handler only sets them when present.
        self.headers = headers
        super().__init__(self.message)


class NotFoundError(AppError):
    status_code = status.HTTP_404_NOT_FOUND
    code = "not_found"


class ConflictError(AppError):
    status_code = status.HTTP_409_CONFLICT
    code = "conflict"


class UnauthorizedError(AppError):
    status_code = status.HTTP_401_UNAUTHORIZED
    code = "unauthorized"


class ForbiddenError(AppError):
    status_code = status.HTTP_403_FORBIDDEN
    code = "forbidden"


class PaymentRequiredError(AppError):
    """The caller's plan does not include this.

    402 rather than 403, and the distinction is the point: the console already
    answers 403 for "you lack the role — ask an owner of your fleet", and this
    is "your fleet lacks the feature — upgrade". Two different remedies, and
    collapsing them into one status makes both messages useless to the person
    reading them.
    """

    status_code = 402
    code = "plan_limit"


class ValidationError(AppError):
    status_code = 422
    code = "validation_error"


class ProviderError(AppError):
    """A downstream provider (SMS, maps, payments) failed."""

    status_code = status.HTTP_502_BAD_GATEWAY
    code = "provider_error"


class RateLimitedError(AppError):
    """Too many requests inside the window. Carries a ``Retry-After`` header so
    a client knows how long to back off, and its own ``rate_limited`` code so a
    429 is distinguishable from any other error by code alone."""

    status_code = status.HTTP_429_TOO_MANY_REQUESTS
    code = "rate_limited"

    def __init__(
        self,
        message: str | None = None,
        *,
        retry_after: int | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        headers = (
            {"Retry-After": str(retry_after)} if retry_after is not None else None
        )
        super().__init__(message, details=details, headers=headers)


def _envelope(code: str, message: str, details: dict[str, Any] | None = None) -> dict[str, Any]:
    return {"error": {"code": code, "message": message, "details": details or {}}}


class ServerErrorEnvelopeMiddleware:
    """Renders unhandled exceptions as the error envelope *inside* the CORS layer.

    Starlette's own ``ServerErrorMiddleware`` — which is what invokes the
    ``Exception`` handler below — always sits outside every user middleware, so
    the 500 it builds never travels back out through ``CORSMiddleware`` and
    carries no ``Access-Control-Allow-Origin``. A browser then blocks the
    response outright, and the Flutter web client, handed an XHR error with no
    status, tells the sender they may be offline rather than that the server
    broke. Catching here, one layer in, keeps CORS on the response.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        started = False

        async def _send(message: Message) -> None:
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
            await send(message)

        try:
            await self.app(scope, receive, _send)
        except Exception as exc:
            # Once the status line is out we cannot replace the response; let it
            # propagate so ServerErrorMiddleware (which also logs it) tears the
            # connection down.
            if started:
                raise
            logger.error("unhandled_exception", error=str(exc), exc_info=exc)
            response = JSONResponse(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                content=_envelope("internal_error", "An unexpected error occurred."),
            )
            await response(scope, receive, send)


def _serialisable(errors: list[dict]) -> list[dict]:
    """Pydantic errors, with the ``ctx`` payload rendered as text.

    A validator that raises ``ValueError`` puts the exception *object* in
    ``ctx``, which json.dumps can't encode — so without this, a custom field
    validator turns its own 422 into a 500.
    """
    return [
        {**e, "ctx": {k: str(v) for k, v in e["ctx"].items()}} if e.get("ctx") else e
        for e in errors
    ]


def register_exception_handlers(app: FastAPI) -> None:
    """Attach handlers that render the uniform error envelope."""

    @app.exception_handler(AppError)
    async def _handle_app_error(_: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=_envelope(exc.code, exc.message, exc.details),
            headers=exc.headers,
        )

    @app.exception_handler(RequestValidationError)
    async def _handle_validation(_: Request, exc: RequestValidationError) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content=_envelope(
                "validation_error",
                "Request validation failed.",
                {"errors": _serialisable(exc.errors())},
            ),
        )

    @app.exception_handler(StarletteHTTPException)
    async def _handle_http(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=_envelope("http_error", str(exc.detail)),
        )

    @app.exception_handler(Exception)
    async def _handle_unexpected(_: Request, exc: Exception) -> JSONResponse:
        logger.error("unhandled_exception", error=str(exc), exc_info=exc)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=_envelope("internal_error", "An unexpected error occurred."),
        )
