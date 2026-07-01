"""Integration tests for places (autocomplete + saved places)."""
from __future__ import annotations

from httpx import AsyncClient


async def test_autocomplete_returns_suggestions(client: AsyncClient) -> None:
    response = await client.get("/api/v1/places/autocomplete", params={"q": "East Legon"})
    assert response.status_code == 200
    results = response.json()
    assert results and all({"place_id", "title", "subtitle"} <= r.keys() for r in results)


async def test_save_and_list_place(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    payload = {
        "label": "Home",
        "address": "Spintex Road, Accra",
        "area": "Spintex",
        "lat": 5.6260,
        "lng": -0.1090,
        "kind": "saved",
    }
    created = await client.post("/api/v1/places", json=payload, headers=auth_headers)
    assert created.status_code == 201

    listed = await client.get("/api/v1/places", headers=auth_headers)
    assert listed.status_code == 200
    assert any(p["label"] == "Home" for p in listed.json())
