"""Integration tests for the attribute-driven catalog.

Covers the three pieces the seller dashboard's item editor is built on: a
store's reusable attributes, the groups that bundle them, and the variant matrix
an item is saved with. The through-line is that none of it is required — a flat
item still posts and reads exactly as it did before any of this existed.
"""
from __future__ import annotations

import io

from httpx import AsyncClient

from tests.test_sellers import register_seller

_API = "/api/v1/seller"

# A 1x1 PNG — the smallest thing the upload routes will accept as an image.
_PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4"
    "890000000a49444154789c6360000002000154a24f200000000049454e44ae426082"
)


async def make_attribute(
    client: AsyncClient,
    headers: dict[str, str],
    *,
    name: str = "Size",
    type: str = "select",
    options: list[str] | None = None,
) -> dict:
    response = await client.post(
        f"{_API}/attributes",
        json={"name": name, "type": type, "options": options or ["S", "M", "L"]},
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()


async def make_item_with_variants(
    client: AsyncClient, headers: dict[str, str], attribute: dict
) -> dict:
    """A shirt in two sizes — the smallest thing with a real matrix."""
    response = await client.post(
        f"{_API}/items",
        json={
            "name": "Kente shirt",
            "price": 120.0,
            "attribute_selection": [
                {
                    "attribute_id": attribute["id"],
                    "name": attribute["name"],
                    "type": attribute["type"],
                    "selected": ["S", "M"],
                }
            ],
            "variants": [
                {
                    "sku": "SIZ-S",
                    "option_values": {"Size": "S"},
                    "price": 120.0,
                    "stock": 4,
                },
                {
                    "sku": "SIZ-M",
                    "option_values": {"Size": "M"},
                    "price": 130.0,
                    "stock": 9,
                },
            ],
        },
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()


# --- attributes ------------------------------------------------------------


async def test_attribute_crud(client: AsyncClient) -> None:
    headers = await register_seller(client)

    created = await make_attribute(client, headers)
    assert created["options"] == ["S", "M", "L"]
    assert created["type"] == "select"

    listed = await client.get(f"{_API}/attributes", headers=headers)
    assert listed.status_code == 200, listed.text
    assert [a["name"] for a in listed.json()] == ["Size"]

    edited = await client.put(
        f"{_API}/attributes/{created['id']}",
        json={"options": ["S", "M", "L", "XL"]},
        headers=headers,
    )
    assert edited.status_code == 200, edited.text
    assert edited.json()["options"] == ["S", "M", "L", "XL"]

    removed = await client.delete(
        f"{_API}/attributes/{created['id']}", headers=headers
    )
    assert removed.status_code == 204, removed.text
    empty = await client.get(f"{_API}/attributes", headers=headers)
    assert empty.json() == []


async def test_attribute_options_are_tidied_and_keep_their_order(
    client: AsyncClient,
) -> None:
    """Blanks and repeats go; S/M/L is not sorted into L/M/S."""
    headers = await register_seller(client)
    created = await make_attribute(
        client, headers, options=["  S ", "M", "", "S", "L"]
    )
    assert created["options"] == ["S", "M", "L"]


async def test_duplicate_attribute_name_is_rejected(client: AsyncClient) -> None:
    headers = await register_seller(client)
    await make_attribute(client, headers)
    clash = await client.post(
        f"{_API}/attributes",
        json={"name": "Size", "options": ["28", "30"]},
        headers=headers,
    )
    assert clash.status_code == 409, clash.text


async def test_a_seller_cannot_touch_another_sellers_attribute(
    client: AsyncClient,
) -> None:
    mine = await register_seller(client)
    attribute = await make_attribute(client, mine)

    theirs = await register_seller(
        client, email="kofi@shop.gh", store_name="Kofi's Place"
    )
    # 404, not 403: someone else's attribute should not be confirmed to exist.
    for response in (
        await client.get(f"{_API}/attributes", headers=theirs),
        await client.put(
            f"{_API}/attributes/{attribute['id']}",
            json={"name": "Nope"},
            headers=theirs,
        ),
    ):
        assert response.status_code in (200, 404)
    assert (
        await client.get(f"{_API}/attributes", headers=theirs)
    ).json() == []
    denied = await client.delete(
        f"{_API}/attributes/{attribute['id']}", headers=theirs
    )
    assert denied.status_code == 404, denied.text


# --- groups ----------------------------------------------------------------


async def test_group_resolves_its_attributes(client: AsyncClient) -> None:
    headers = await register_seller(client)
    size = await make_attribute(client, headers)
    colour = await make_attribute(
        client, headers, name="Colour", type="color", options=["black", "white"]
    )

    created = await client.post(
        f"{_API}/attribute-groups",
        json={"name": "Apparel", "attribute_ids": [size["id"], colour["id"]]},
        headers=headers,
    )
    assert created.status_code == 201, created.text
    body = created.json()
    # Resolved inline — the editor needs each attribute's options to tick them.
    assert sorted(a["name"] for a in body["attributes"]) == ["Colour", "Size"]
    assert [a["options"] for a in body["attributes"] if a["name"] == "Colour"] == [
        ["black", "white"]
    ]


async def test_group_rejects_an_attribute_from_another_store(
    client: AsyncClient,
) -> None:
    mine = await register_seller(client)
    attribute = await make_attribute(client, mine)

    theirs = await register_seller(
        client, email="kofi@shop.gh", store_name="Kofi's Place"
    )
    denied = await client.post(
        f"{_API}/attribute-groups",
        json={"name": "Borrowed", "attribute_ids": [attribute["id"]]},
        headers=theirs,
    )
    assert denied.status_code == 422, denied.text


async def test_deleting_an_attribute_detaches_it_from_its_group(
    client: AsyncClient,
) -> None:
    headers = await register_seller(client)
    size = await make_attribute(client, headers)
    colour = await make_attribute(
        client, headers, name="Colour", type="color", options=["black"]
    )
    group = await client.post(
        f"{_API}/attribute-groups",
        json={"name": "Apparel", "attribute_ids": [size["id"], colour["id"]]},
        headers=headers,
    )
    assert group.status_code == 201, group.text

    await client.delete(f"{_API}/attributes/{size['id']}", headers=headers)

    groups = await client.get(f"{_API}/attribute-groups", headers=headers)
    assert groups.status_code == 200, groups.text
    # The group survives, one attribute lighter.
    assert [a["name"] for a in groups.json()[0]["attributes"]] == ["Colour"]


# --- variants --------------------------------------------------------------


async def test_item_saves_its_variant_matrix(client: AsyncClient) -> None:
    headers = await register_seller(client)
    size = await make_attribute(client, headers)
    item = await make_item_with_variants(client, headers, size)

    assert [v["sku"] for v in item["variants"]] == ["SIZ-S", "SIZ-M"]
    assert [v["price"] for v in item["variants"]] == [120.0, 130.0]
    # Named the way the seller ticked it, so a packing list reads.
    assert [v["label"] for v in item["variants"]] == ["S", "M"]
    assert item["total_stock"] == 13
    assert item["attribute_selection"][0]["selected"] == ["S", "M"]


async def test_a_flat_item_still_has_no_variants(client: AsyncClient) -> None:
    """The path a seller takes when a name and a price is all they want."""
    headers = await register_seller(client)
    created = await client.post(
        f"{_API}/items", json={"name": "Jollof", "price": 35.0}, headers=headers
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["variants"] == []
    assert body["attribute_selection"] == []
    # None, not 0 — nothing is being counted, which is not "none left".
    assert body["total_stock"] is None


async def test_resaving_keeps_variant_ids_and_untouched_stock(
    client: AsyncClient,
) -> None:
    """The reason variants reconcile by SKU instead of being rebuilt.

    A seller adding a third size re-sends the whole matrix. If that replaced the
    rows, every surviving combination would get a new id — orphaning the orders
    that reference them — and the stock counts they never edited would reset.
    """
    headers = await register_seller(client)
    size = await make_attribute(client, headers)
    item = await make_item_with_variants(client, headers, size)
    before = {v["sku"]: v for v in item["variants"]}

    resaved = await client.put(
        f"{_API}/items/{item['id']}",
        json={
            "attribute_selection": [
                {
                    "attribute_id": size["id"],
                    "name": "Size",
                    "type": "select",
                    "selected": ["S", "M", "L"],
                }
            ],
            "variants": [
                # S is re-sent unchanged, M is re-priced, L is new.
                {"sku": "SIZ-S", "option_values": {"Size": "S"}, "price": 120.0, "stock": 4},
                {"sku": "SIZ-M", "option_values": {"Size": "M"}, "price": 140.0, "stock": 9},
                {"sku": "SIZ-L", "option_values": {"Size": "L"}, "price": 150.0, "stock": 2},
            ],
        },
        headers=headers,
    )
    assert resaved.status_code == 200, resaved.text
    after = {v["sku"]: v for v in resaved.json()["variants"]}

    assert after["SIZ-S"]["id"] == before["SIZ-S"]["id"]
    assert after["SIZ-M"]["id"] == before["SIZ-M"]["id"]
    assert after["SIZ-S"]["stock"] == 4
    assert after["SIZ-M"]["price"] == 140.0
    assert after["SIZ-L"]["stock"] == 2


async def test_dropping_a_variant_removes_it(client: AsyncClient) -> None:
    headers = await register_seller(client)
    size = await make_attribute(client, headers)
    item = await make_item_with_variants(client, headers, size)

    trimmed = await client.put(
        f"{_API}/items/{item['id']}",
        json={
            "variants": [
                {"sku": "SIZ-S", "option_values": {"Size": "S"}, "price": 120.0, "stock": 4}
            ]
        },
        headers=headers,
    )
    assert trimmed.status_code == 200, trimmed.text
    assert [v["sku"] for v in trimmed.json()["variants"]] == ["SIZ-S"]


async def test_duplicate_skus_are_rejected(client: AsyncClient) -> None:
    headers = await register_seller(client)
    clash = await client.post(
        f"{_API}/items",
        json={
            "name": "Kente shirt",
            "price": 120.0,
            "variants": [
                {"sku": "SIZ-S", "option_values": {"Size": "S"}, "price": 120.0},
                {"sku": "SIZ-S", "option_values": {"Size": "M"}, "price": 130.0},
            ],
        },
        headers=headers,
    )
    assert clash.status_code == 422, clash.text


async def test_an_inline_edit_leaves_the_matrix_alone(client: AsyncClient) -> None:
    """Renaming or hiding an item must not wipe variants it never mentioned."""
    headers = await register_seller(client)
    size = await make_attribute(client, headers)
    item = await make_item_with_variants(client, headers, size)

    renamed = await client.put(
        f"{_API}/items/{item['id']}",
        json={"name": "Kente shirt (new)", "is_available": False},
        headers=headers,
    )
    assert renamed.status_code == 200, renamed.text
    body = renamed.json()
    assert body["name"] == "Kente shirt (new)"
    assert len(body["variants"]) == 2


async def test_photos_group_into_sets_a_variant_can_point_at(
    client: AsyncClient,
) -> None:
    """The reason sets exist: one upload covers every size of that colour."""
    headers = await register_seller(client)
    size = await make_attribute(client, headers)
    item = await make_item_with_variants(client, headers, size)

    first = await client.post(
        f"{_API}/items/{item['id']}/images?label=Black",
        files={"file": ("front.png", io.BytesIO(_PNG), "image/png")},
        headers=headers,
    )
    assert first.status_code == 201, first.text
    sets = first.json()["image_sets"]
    assert len(sets) == 1
    assert sets[0]["label"] == "Black"
    assert len(sets[0]["images"]) == 1

    # A second shot of the same colour joins the set it names.
    set_id = sets[0]["id"]
    second = await client.post(
        f"{_API}/items/{item['id']}/images?set_id={set_id}",
        files={"file": ("back.png", io.BytesIO(_PNG), "image/png")},
        headers=headers,
    )
    assert second.status_code == 201, second.text
    assert len(second.json()["image_sets"][0]["images"]) == 2

    # Both sizes share it, and the photos serve back without a token.
    assigned = await client.put(
        f"{_API}/items/{item['id']}",
        json={
            "variants": [
                {
                    "sku": "SIZ-S",
                    "option_values": {"Size": "S"},
                    "price": 120.0,
                    "image_set_id": set_id,
                },
                {
                    "sku": "SIZ-M",
                    "option_values": {"Size": "M"},
                    "price": 130.0,
                    "image_set_id": set_id,
                },
            ]
        },
        headers=headers,
    )
    assert assigned.status_code == 200, assigned.text
    assert {v["image_set_id"] for v in assigned.json()["variants"]} == {set_id}

    image_id = second.json()["image_sets"][0]["images"][0]["id"]
    served = await client.get(f"/api/v1/stores/items/images/{image_id}")
    assert served.status_code == 200, served.text
    assert served.content == _PNG


async def test_deleting_a_photo_keeps_the_set(client: AsyncClient) -> None:
    headers = await register_seller(client)
    size = await make_attribute(client, headers)
    item = await make_item_with_variants(client, headers, size)

    uploaded = await client.post(
        f"{_API}/items/{item['id']}/images?label=Black",
        files={"file": ("front.png", io.BytesIO(_PNG), "image/png")},
        headers=headers,
    )
    image_id = uploaded.json()["image_sets"][0]["images"][0]["id"]

    removed = await client.delete(
        f"{_API}/items/{item['id']}/images/{image_id}", headers=headers
    )
    assert removed.status_code == 200, removed.text
    sets = removed.json()["image_sets"]
    # The colour survives its last photo — the seller is usually replacing one.
    assert len(sets) == 1
    assert sets[0]["images"] == []


async def test_a_variant_cannot_borrow_another_items_photos(
    client: AsyncClient,
) -> None:
    headers = await register_seller(client)
    size = await make_attribute(client, headers)
    shirt = await make_item_with_variants(client, headers, size)
    other = await client.post(
        f"{_API}/items", json={"name": "Jollof", "price": 35.0}, headers=headers
    )
    assert other.status_code == 201, other.text

    uploaded = await client.post(
        f"{_API}/items/{shirt['id']}/images?label=Black",
        files={"file": ("front.png", io.BytesIO(_PNG), "image/png")},
        headers=headers,
    )
    set_id = uploaded.json()["image_sets"][0]["id"]

    denied = await client.put(
        f"{_API}/items/{other.json()['id']}",
        json={
            "variants": [
                {
                    "sku": "REG",
                    "option_values": {"Portion": "Regular"},
                    "price": 35.0,
                    "image_set_id": set_id,
                }
            ]
        },
        headers=headers,
    )
    assert denied.status_code == 422, denied.text


async def test_untracked_stock_is_not_zero_stock(client: AsyncClient) -> None:
    headers = await register_seller(client)
    created = await client.post(
        f"{_API}/items",
        json={
            "name": "Jollof",
            "price": 35.0,
            "variants": [
                {"sku": "REG", "option_values": {"Portion": "Regular"}, "price": 35.0},
                {"sku": "LRG", "option_values": {"Portion": "Large"}, "price": 45.0},
            ],
        },
        headers=headers,
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["total_stock"] is None
    # Nothing counted means everything is orderable.
    assert all(v["in_stock"] for v in body["variants"])


# --- flat items that count their stock -------------------------------------
#
# Stock lives on the variant, so a flat item — a fridge, a phone — had nowhere
# to put a number. It now materializes one optionless variant to hold it. The
# thing these tests pin is that the counter never surfaces as an *option*:
# sellers didn't create one, and customers must not be asked to pick it.


async def test_a_flat_item_can_count_its_stock(client: AsyncClient) -> None:
    headers = await register_seller(client)
    created = await client.post(
        f"{_API}/items",
        json={"name": 'Samsung 43" TV', "price": 2400.0, "stock": 4},
        headers=headers,
    )
    assert created.status_code == 201, created.text
    body = created.json()

    assert body["total_stock"] == 4
    # Counted, but still not something anyone chooses between.
    assert body["has_options"] is False
    assert len(body["variants"]) == 1
    counter = body["variants"][0]
    assert counter["is_default"] is True
    assert counter["option_values"] == {}
    assert counter["label"] == ""
    # Priced like the item, because that is the price anyone pays.
    assert counter["price"] == 2400.0


async def test_a_flat_item_counts_nothing_by_default(client: AsyncClient) -> None:
    """The jollof case. Omitting stock must not invent a counter."""
    headers = await register_seller(client)
    created = await client.post(
        f"{_API}/items",
        json={"name": "Jollof", "price": 35.0},
        headers=headers,
    )
    assert created.status_code == 201, created.text
    assert created.json()["variants"] == []
    assert created.json()["total_stock"] is None
    assert created.json()["has_options"] is False


async def test_the_counter_keeps_its_id_when_the_item_is_re_saved(
    client: AsyncClient,
) -> None:
    """The editor re-sends an empty matrix on every save of a flat item.

    Recreating the counter each time would hand it a new id and cut every past
    order's line loose from it, so the row has to survive.
    """
    headers = await register_seller(client)
    created = await client.post(
        f"{_API}/items",
        json={"name": "Kettle", "price": 180.0, "stock": 9},
        headers=headers,
    )
    first = created.json()["variants"][0]["id"]

    saved = await client.put(
        f"{_API}/items/{created.json()['id']}",
        json={
            "name": "Electric kettle",
            "price": 190.0,
            "attribute_selection": [],
            "variants": [],
            "stock": 7,
        },
        headers=headers,
    )
    assert saved.status_code == 200, saved.text
    body = saved.json()
    assert len(body["variants"]) == 1
    assert body["variants"][0]["id"] == first, "same row, re-counted"
    assert body["total_stock"] == 7
    # The counter's price follows the item's — it is what a customer is charged.
    assert body["variants"][0]["price"] == 190.0


async def test_a_re_priced_flat_item_re_prices_its_counter(
    client: AsyncClient,
) -> None:
    """A quick inline edit sends the price and nothing else."""
    headers = await register_seller(client)
    created = await client.post(
        f"{_API}/items",
        json={"name": "Fan", "price": 260.0, "stock": 3},
        headers=headers,
    )
    saved = await client.put(
        f"{_API}/items/{created.json()['id']}",
        json={"price": 300.0},
        headers=headers,
    )
    assert saved.status_code == 200, saved.text
    assert saved.json()["variants"][0]["price"] == 300.0
    assert saved.json()["total_stock"] == 3, "untouched by a re-price"


async def test_a_seller_can_stop_counting(client: AsyncClient) -> None:
    headers = await register_seller(client)
    created = await client.post(
        f"{_API}/items",
        json={"name": "Blender", "price": 320.0, "stock": 6},
        headers=headers,
    )
    stopped = await client.put(
        f"{_API}/items/{created.json()['id']}",
        json={"stock": None},
        headers=headers,
    )
    assert stopped.status_code == 200, stopped.text
    assert stopped.json()["variants"] == []
    assert stopped.json()["total_stock"] is None


async def test_omitting_stock_leaves_the_count_alone(client: AsyncClient) -> None:
    """Null means "stop counting"; absent means "don't touch it"."""
    headers = await register_seller(client)
    created = await client.post(
        f"{_API}/items",
        json={"name": "Iron", "price": 140.0, "stock": 5},
        headers=headers,
    )
    renamed = await client.put(
        f"{_API}/items/{created.json()['id']}",
        json={"name": "Steam iron"},
        headers=headers,
    )
    assert renamed.status_code == 200, renamed.text
    assert renamed.json()["total_stock"] == 5


async def test_giving_a_counted_item_real_options_retires_the_counter(
    client: AsyncClient,
) -> None:
    headers = await register_seller(client)
    created = await client.post(
        f"{_API}/items",
        json={"name": "Tee", "price": 60.0, "stock": 12},
        headers=headers,
    )
    grown = await client.put(
        f"{_API}/items/{created.json()['id']}",
        json={
            "attribute_selection": [
                {"name": "Size", "type": "select", "selected": ["S", "M"]}
            ],
            "variants": [
                {"sku": "S", "option_values": {"Size": "S"}, "price": 60.0, "stock": 4},
                {"sku": "M", "option_values": {"Size": "M"}, "price": 60.0, "stock": 8},
            ],
        },
        headers=headers,
    )
    assert grown.status_code == 200, grown.text
    body = grown.json()
    assert {v["sku"] for v in body["variants"]} == {"S", "M"}
    assert body["has_options"] is True
    assert body["total_stock"] == 12  # 4 + 8, counted per option now


async def test_counting_an_item_that_has_options_is_refused(
    client: AsyncClient,
) -> None:
    """Silently ignoring it would leave the seller thinking they set a number."""
    headers = await register_seller(client)
    created = await client.post(
        f"{_API}/items",
        json={
            "name": "Jollof",
            "price": 35.0,
            "variants": [
                {"sku": "REG", "option_values": {"Portion": "Regular"}, "price": 35.0}
            ],
        },
        headers=headers,
    )
    denied = await client.put(
        f"{_API}/items/{created.json()['id']}",
        json={"stock": 10},
        headers=headers,
    )
    assert denied.status_code == 422, denied.text
    assert "counted per option" in denied.text


async def test_the_counter_cannot_be_hijacked_into_an_option(
    client: AsyncClient,
) -> None:
    """A matrix row that lands on the counter's SKU is a real option.

    The reserved SKU is an implementation detail, not a back door: anything the
    editor sends is a combination customers choose between.
    """
    headers = await register_seller(client)
    created = await client.post(
        f"{_API}/items",
        json={"name": "Mug", "price": 25.0, "stock": 5},
        headers=headers,
    )
    saved = await client.put(
        f"{_API}/items/{created.json()['id']}",
        json={
            "variants": [
                {
                    "sku": "__stock__",
                    "option_values": {"Colour": "blue"},
                    "price": 25.0,
                }
            ]
        },
        headers=headers,
    )
    assert saved.status_code == 200, saved.text
    body = saved.json()
    assert len(body["variants"]) == 1
    assert body["variants"][0]["is_default"] is False
    assert body["has_options"] is True
