"""The flag that keeps us out of the money path.

The rest of the suite runs with ``FEATURE_PLATFORM_PAYMENTS`` on so the parked
Paystack code keeps its coverage (see ``conftest``). This file covers the
configuration everything actually ships with: **off**.

The check is that the routes are *absent*, not that they refuse. Collecting a
delivery fare is what would put us back inside Ghana's Payment Systems and
Services Act 2019, so the flag gates router registration rather than the
handlers — an endpoint that does not exist cannot be reached by a mistake in an
auth check.
"""
from __future__ import annotations

import pytest
from fastapi import FastAPI

from app.core.config import get_settings

# Module-relative: each router already carries its own prefix, and the /api/v1
# mount adds nothing this test cares about.
_MONEY_PATHS = (
    "/payment-methods",
    "/webhooks/paystack",
)


def _flatten(routes: object) -> set[str]:
    """Every path a set of routes can serve, following included sub-routers.

    This FastAPI keeps an included router lazy (``_IncludedRouter``) rather than
    copying its routes up, so a plain ``{r.path for r in app.routes}`` sees only
    the app's own handlers. Recurse through ``original_router`` instead.
    """
    found: set[str] = set()
    for route in routes:  # type: ignore[union-attr]
        inner = getattr(route, "original_router", None)
        if inner is not None:
            found |= _flatten(inner.routes)
            continue
        path = getattr(route, "path", None)
        if path:
            found.add(path)
    return found


def _paths_for(monkeypatch: pytest.MonkeyPatch, *, enabled: bool) -> set[str]:
    """Build a fresh app under the given flag and return its mounted route paths.

    Two wrinkles make this fiddlier than reading ``api_router.routes``. FastAPI
    keeps an included router lazy until it is mounted, so the paths only exist
    once the router is attached to an app. And ``get_settings`` is ``lru_cache``d
    while the router is assembled at *import* time, so the cache has to be
    cleared on both sides of the rebuild — once to pick the patched value up,
    and once on the way out so the module-level app the rest of the suite shares
    is not left holding this test's settings.
    """
    monkeypatch.setenv("FEATURE_PLATFORM_PAYMENTS", "true" if enabled else "false")
    get_settings.cache_clear()
    import importlib

    import app.api.v1.router as router_module

    try:
        importlib.reload(router_module)
        probe = FastAPI()
        probe.include_router(router_module.api_router, prefix="/api/v1")
        return _flatten(probe.routes)
    finally:
        monkeypatch.undo()
        get_settings.cache_clear()
        importlib.reload(router_module)


def test_money_routes_are_absent_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    paths = _paths_for(monkeypatch, enabled=False)
    for path in _MONEY_PATHS:
        assert path not in paths, f"{path} is registered with the flag off"


def test_money_routes_appear_only_when_switched_on(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    paths = _paths_for(monkeypatch, enabled=True)
    for path in _MONEY_PATHS:
        assert path in paths


def test_the_flag_defaults_to_off() -> None:
    """The default in code, independent of any environment the suite sets."""
    from app.core.config import Settings

    assert Settings.model_fields["feature_platform_payments"].default is False
