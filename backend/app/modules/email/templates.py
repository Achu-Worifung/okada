"""Every email OkadaDrop sends, one function each.

Each returns a complete :class:`EmailMessage` — subject, HTML and plain text —
built from the blocks in :mod:`app.modules.email.layout`. Copy follows the
product voice: direct, plain, short verbs, no hype. One action per email, and it
is the reason the email was sent.

Adding a message means adding a function here and nothing else: the shell, the
palette and the plain-text footer are already decided.
"""
from __future__ import annotations

from collections.abc import Sequence

from app.modules.email import layout as L
from app.providers.email.base import EmailMessage


def _expiry_note(ttl_hours: int) -> str:
    hours = "24 hours" if ttl_hours == 24 else f"{ttl_hours} hours"
    return f"The link works for {hours}, and only once."


# --- address verification --------------------------------------------------


def verify_developer_email(
    *, to: str, company: str, verify_url: str, ttl_hours: int
) -> EmailMessage:
    """Sent at developer signup, and again whenever they ask for it."""
    content = (
        L.heading("Confirm your email")
        + L.paragraph(
            f"You created an OkadaDrop developer account for {L.strong(company)}. "
            "Confirm this address and you can mint API keys straight away.",
            top=14,
        )
        + L.button("Confirm my email", verify_url)
        + L.panel(_expiry_note(ttl_hours))
        + L.fallback_link(verify_url)
    )
    text = L.text_document(
        lines=[
            "Confirm your email",
            f"You created an OkadaDrop developer account for {company}. Confirm "
            "this address and you can mint API keys straight away.",
            f"Confirm your email:\n{verify_url}",
            _expiry_note(ttl_hours),
        ]
    )
    return EmailMessage(
        to=to,
        subject="Confirm your email to mint API keys",
        html=L.document(
            title="Confirm your email",
            preheader=(
                "One tap and your OkadaDrop developer account is confirmed. "
                + _expiry_note(ttl_hours)
            ),
            content=content,
        ),
        text=text,
    )


def verify_seller_email(
    *, to: str, store_name: str, verify_url: str, ttl_hours: int
) -> EmailMessage:
    """Sent at seller signup, and again whenever they ask for it."""
    content = (
        L.heading("Confirm your email")
        + L.paragraph(
            f"You created {L.strong(store_name)} on OkadaDrop. Confirm this "
            "address and you can open the store to customers.",
            top=14,
        )
        + L.button("Confirm my email", verify_url)
        + L.panel(_expiry_note(ttl_hours))
        + L.fallback_link(verify_url)
    )
    text = L.text_document(
        lines=[
            "Confirm your email",
            f"You created {store_name} on OkadaDrop. Confirm this address and "
            "you can open the store to customers.",
            f"Confirm your email:\n{verify_url}",
            _expiry_note(ttl_hours),
        ]
    )
    return EmailMessage(
        to=to,
        subject="Confirm your email to open your store",
        html=L.document(
            title="Confirm your email",
            preheader=(
                "One tap and your OkadaDrop store is confirmed. "
                + _expiry_note(ttl_hours)
            ),
            content=content,
        ),
        text=text,
    )


# --- confirmed -------------------------------------------------------------
#
# Sent once, the moment the link is opened. It is a receipt as much as a
# welcome: the address is now attached to an account that can spend money and
# take orders, and the owner of the inbox should be told so in writing.


_DEVELOPER_STEPS: tuple[tuple[str, str], ...] = (
    (
        "Mint an API key",
        "In the dashboard, under Keys. The secret is shown once, at that "
        "moment, and never again.",
    ),
    (
        "Register a Mobile Money account",
        "Deliveries are prepaid, so a key with nothing to bill behind it is "
        "refused at booking.",
    ),
    (
        "Point a webhook at your server",
        "Accepted, picked up, in transit, delivered — each one POSTed to you "
        "and signed, so you never poll.",
    ),
)

_SELLER_STEPS: tuple[tuple[str, str], ...] = (
    (
        "Set your pickup location",
        "The address a rider collects from. The store can't open without it.",
    ),
    (
        "Add your items",
        "Name, price, and a line about it. Hide anything that's sold out "
        "instead of deleting it.",
    ),
    (
        "Open the store",
        "Customers see you in the shop. Mark an order ready and we send a "
        "rider to collect it.",
    ),
)


def developer_verified(*, to: str, company: str, console_url: str) -> EmailMessage:
    content = (
        L.heading("You're verified")
        + L.paragraph(
            f"{L.strong(company)} is confirmed. Three things stand between you "
            "and a live booking.",
            top=14,
        )
        + L.steps("Getting to your first delivery", _DEVELOPER_STEPS)
        + L.button("Open the dashboard", console_url)
    )
    text = L.text_document(
        lines=[
            "You're verified",
            f"{company} is confirmed. Three things stand between you and a live "
            "booking.",
            "\n".join(
                f"{i + 1}. {name} — {body}"
                for i, (name, body) in enumerate(_DEVELOPER_STEPS)
            ),
            f"Open the dashboard:\n{console_url}",
        ]
    )
    return EmailMessage(
        to=to,
        subject="Your OkadaDrop developer account is live",
        html=L.document(
            title="You're verified",
            preheader="Mint a key, register billing, and your next request books "
            "a real delivery.",
            content=content,
        ),
        text=text,
    )


def seller_new_order(
    *,
    to: str,
    store_name: str,
    lines: Sequence[tuple[str, int]],
    total: float,
    dropoff_address: str,
    console_url: str,
) -> EmailMessage:
    """Sent the moment a customer's order is paid for.

    A seller works the web dashboard, not the app, so they hold no push token —
    this mail (and the SMS beside it) is how the order actually reaches them.
    The item list is in the body on purpose: a seller reading it on a phone
    should be able to start packing before they open anything.
    """
    item_count = sum(quantity for _, quantity in lines)
    summary = "<br>".join(
        f"{L.esc(name)} × {quantity}" for name, quantity in lines
    )
    content = (
        L.heading("New order")
        + L.paragraph(
            f"{L.strong(store_name)} has an order for "
            f"{L.strong(f'GH₵ {total:.2f}')}. Accept it in your dashboard and "
            "we'll send a rider to collect it.",
            top=14,
        )
        + L.panel(f"{summary}<br><br>Deliver to: {L.esc(dropoff_address)}")
        + L.button("Open your dashboard", console_url)
    )
    text = L.text_document(
        lines=[
            "New order",
            f"{store_name} has an order for GH₵ {total:.2f}. Accept it in your "
            "dashboard and we'll send a rider to collect it.",
            "\n".join(f"{name} x {quantity}" for name, quantity in lines),
            f"Deliver to: {dropoff_address}",
            f"Open your dashboard:\n{console_url}",
        ]
    )
    plural = "item" if item_count == 1 else "items"
    return EmailMessage(
        to=to,
        subject=f"New order · GH₵ {total:.2f}",
        html=L.document(
            title="New order",
            preheader=(
                f"{item_count} {plural} for {store_name}. Accept it and we'll "
                "send a rider."
            ),
            content=content,
        ),
        text=text,
    )


def seller_verified(*, to: str, store_name: str, console_url: str) -> EmailMessage:
    content = (
        L.heading("You're verified")
        + L.paragraph(
            f"{L.strong(store_name)} is confirmed. Three things and you're "
            "taking orders.",
            top=14,
        )
        + L.steps("Getting your store open", _SELLER_STEPS)
        + L.button("Open your dashboard", console_url)
    )
    text = L.text_document(
        lines=[
            "You're verified",
            f"{store_name} is confirmed. Three things and you're taking orders.",
            "\n".join(
                f"{i + 1}. {name} — {body}"
                for i, (name, body) in enumerate(_SELLER_STEPS)
            ),
            f"Open your dashboard:\n{console_url}",
        ]
    )
    return EmailMessage(
        to=to,
        subject="Your OkadaDrop store is ready to open",
        html=L.document(
            title="You're verified",
            preheader="Set your pickup point, add your items, and open to "
            "customers.",
            content=content,
        ),
        text=text,
    )
