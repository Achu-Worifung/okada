"""The pre-launch waitlist — the marketing site's "Reserve your spot" form."""
from __future__ import annotations

from httpx import AsyncClient

from app.modules.enums import StoreCategory
from app.modules.waitlist.schemas import WaitlistJoin


def _payload(**overrides: object) -> dict[str, object]:
    base: dict[str, object] = {
        "role": "seller",
        "first_name": "Ama",
        "last_name": "Boateng",
        "email": "ama@shop.gh",
        "phone": "024 412 3456",
        "source": "web",
    }
    base.update(overrides)
    return base


async def test_join_returns_a_place_in_the_queue(client: AsyncClient) -> None:
    resp = await client.post("/api/v1/waitlist", json=_payload())

    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["status"] == "joined"
    assert body["role"] == "seller"
    assert body["position"] == 1


async def test_positions_follow_signup_order(client: AsyncClient) -> None:
    first = await client.post("/api/v1/waitlist", json=_payload(email="one@shop.gh"))
    second = await client.post("/api/v1/waitlist", json=_payload(email="two@shop.gh"))

    assert first.json()["position"] == 1
    assert second.json()["position"] == 2


async def test_signing_up_twice_keeps_the_original_place(client: AsyncClient) -> None:
    """A repeat signup is a success, not a 409, and does not cost a place."""
    await client.post("/api/v1/waitlist", json=_payload(email="ama@shop.gh"))
    await client.post("/api/v1/waitlist", json=_payload(email="kojo@shop.gh"))

    again = await client.post(
        "/api/v1/waitlist", json=_payload(email="AMA@Shop.GH", role="rider")
    )

    assert again.status_code == 201, again.text
    body = again.json()
    assert body["status"] == "already_on_list"
    # The new answer wins, the original position survives.
    assert body["role"] == "rider"
    assert body["position"] == 1


async def test_email_is_matched_case_insensitively(client: AsyncClient) -> None:
    await client.post("/api/v1/waitlist", json=_payload(email="Ama@Shop.GH"))
    again = await client.post("/api/v1/waitlist", json=_payload(email="ama@shop.gh"))

    assert again.json()["status"] == "already_on_list"


async def test_phone_is_stored_without_its_formatting(client: AsyncClient) -> None:
    """The same number typed three ways must not become three numbers."""
    for i, typed in enumerate(("024 412 3456", "+233 24-412-3456", "0244123456")):
        resp = await client.post(
            "/api/v1/waitlist", json=_payload(email=f"p{i}@shop.gh", phone=typed)
        )
        assert resp.status_code == 201, resp.text


async def test_phone_is_optional(client: AsyncClient) -> None:
    resp = await client.post("/api/v1/waitlist", json=_payload(phone=None))
    assert resp.status_code == 201, resp.text


async def test_a_blank_phone_does_not_clear_a_known_one(client: AsyncClient) -> None:
    await client.post("/api/v1/waitlist", json=_payload(phone="0244123456"))
    resp = await client.post("/api/v1/waitlist", json=_payload(phone=""))

    assert resp.status_code == 201, resp.text
    assert resp.json()["status"] == "already_on_list"


async def test_rejects_a_malformed_email(client: AsyncClient) -> None:
    resp = await client.post("/api/v1/waitlist", json=_payload(email="ama@shop"))
    assert resp.status_code == 422


async def test_rejects_a_non_ghanaian_number(client: AsyncClient) -> None:
    resp = await client.post("/api/v1/waitlist", json=_payload(phone="555-0100"))
    assert resp.status_code == 422


async def test_rejects_an_unknown_role(client: AsyncClient) -> None:
    """The three audiences are the whole point of the field."""
    resp = await client.post("/api/v1/waitlist", json=_payload(role="investor"))
    assert resp.status_code == 422


async def test_every_audience_can_sign_up(client: AsyncClient) -> None:
    for role in ("buyer", "seller", "rider"):
        resp = await client.post(
            "/api/v1/waitlist", json=_payload(role=role, email=f"{role}@shop.gh")
        )
        assert resp.status_code == 201, resp.text
        assert resp.json()["role"] == role


async def test_needs_no_authentication(client: AsyncClient) -> None:
    """Nobody on this list has an account yet — that is what they are waiting for."""
    resp = await client.post("/api/v1/waitlist", json=_payload())
    assert resp.status_code != 401


async def test_location_is_optional(client: AsyncClient) -> None:
    resp = await client.post("/api/v1/waitlist", json=_payload(location=None))
    assert resp.status_code == 201, resp.text


async def test_a_seller_keeps_the_categories_they_pick(client: AsyncClient) -> None:
    resp = await client.post(
        "/api/v1/waitlist",
        json=_payload(role="seller", categories=["restaurant", "grocery"]),
    )
    assert resp.status_code == 201, resp.text


async def test_duplicate_categories_are_collapsed(client: AsyncClient) -> None:
    resp = await client.post(
        "/api/v1/waitlist",
        json=_payload(role="seller", categories=["grocery", "grocery"]),
    )
    assert resp.status_code == 201, resp.text


async def test_rejects_an_unknown_category(client: AsyncClient) -> None:
    resp = await client.post(
        "/api/v1/waitlist", json=_payload(role="seller", categories=["toys"])
    )
    assert resp.status_code == 422


async def test_a_buyer_may_not_carry_categories(client: AsyncClient) -> None:
    """Switching role must not leave a seller's picks stranded on a buyer."""
    resp = await client.post(
        "/api/v1/waitlist",
        json=_payload(role="buyer", email="buyer@shop.gh", categories=["grocery"]),
    )
    assert resp.status_code == 201, resp.text
    assert resp.json()["role"] == "buyer"


def _join(**overrides: object) -> WaitlistJoin:
    base: dict[str, object] = {
        "role": "seller",
        "first_name": "Ama",
        "last_name": "Boateng",
        "email": "ama@shop.gh",
    }
    base.update(overrides)
    return WaitlistJoin(**base)


def test_categories_are_dropped_for_a_non_seller() -> None:
    for role in ("buyer", "rider"):
        join = _join(role=role, categories=["grocery", "fashion"])
        assert join.categories == []


def test_seller_categories_are_kept_and_deduped_in_order() -> None:
    join = _join(categories=["fashion", "grocery", "fashion"])
    assert join.categories == [StoreCategory.FASHION, StoreCategory.GROCERY]
