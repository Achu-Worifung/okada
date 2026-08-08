"""Integration tests for places (autocomplete + saved places)."""
from __future__ import annotations

from httpx import AsyncClient


async def test_autocomplete_returns_suggestions(client: AsyncClient) -> None:
    response = await client.get("/api/v1/places/autocomplete", params={"q": "East Legon"})
    assert response.status_code == 200
    results = response.json()
    assert results and all({"place_id", "title", "subtitle"} <= r.keys() for r in results)


async def test_autocomplete_accepts_an_empty_query(client: AsyncClient) -> None:
    """The home screen's suggested destinations ask for the default list."""
    response = await client.get("/api/v1/places/autocomplete", params={"q": ""})
    assert response.status_code == 200, response.text
    assert response.json()  # the dev provider answers "" with its canned places


async def test_autocomplete_accepts_a_searcher_location(client: AsyncClient) -> None:
    """Both coordinates are optional, and half of one is simply ignored."""
    for params in (
        {"q": "East Legon", "lat": 5.6037, "lng": -0.1870},
        {"q": "East Legon", "lat": 5.6037},
    ):
        response = await client.get("/api/v1/places/autocomplete", params=params)
        assert response.status_code == 200, response.text
        assert response.json()


async def test_route_returns_polyline(client: AsyncClient) -> None:
    response = await client.get(
        "/api/v1/places/route",
        params={
            "origin_lat": 5.5560,
            "origin_lng": -0.1820,
            "dest_lat": 5.6360,
            "dest_lng": -0.1530,
        },
    )
    assert response.status_code == 200, response.text
    points = response.json()["points"]
    assert len(points) >= 2
    # Origin first, destination last.
    assert points[0]["lat"] == 5.5560 and points[0]["lng"] == -0.1820
    assert points[-1]["lat"] == 5.6360 and points[-1]["lng"] == -0.1530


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
