"""Every email OkadaDrop sends, one function each.

Each returns a complete :class:`EmailMessage` — subject, HTML and plain text —
built from the blocks in :mod:`app.modules.email.layout`. Copy follows the
product voice: direct, plain, short verbs, no hype. One action per email, and it
is the reason the email was sent.

Adding a message means adding a function here and nothing else: the shell, the
palette and the plain-text footer are already decided.
"""
from __future__ import annotations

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


def reset_fleet_password(
    *, to: str, company: str, reset_url: str, ttl_hours: int
) -> EmailMessage:
    """Sent when someone asks to reset a fleet console account's password."""
    content = (
        L.heading("Reset your password")
        + L.paragraph(
            f"Someone asked to reset the console password for {L.strong(company)}. "
            "If that was you, choose a new one below.",
            top=14,
        )
        + L.button("Choose a new password", reset_url)
        + L.panel(_expiry_note(ttl_hours))
        + L.paragraph(
            "If you didn&rsquo;t ask for this, you can ignore this email — your "
            "password stays the same.",
            tone="muted",
            top=20,
        )
        + L.fallback_link(reset_url)
    )
    text = L.text_document(
        lines=[
            "Reset your password",
            f"Someone asked to reset the console password for {company}. If that "
            "was you, choose a new one:",
            f"Choose a new password:\n{reset_url}",
            _expiry_note(ttl_hours),
            "If you didn't ask for this, you can ignore this email — your "
            "password stays the same.",
        ]
    )
    return EmailMessage(
        to=to,
        subject="Reset your OkadaDrop console password",
        html=L.document(
            title="Reset your password",
            preheader="Choose a new console password. " + _expiry_note(ttl_hours),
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
        "Set your service regions",
        "Jobs are dispatched to your own riders inside the areas you cover, "
        "so nothing goes out before you have drawn them.",
    ),
    (
        "Point a webhook at your server",
        "Accepted, picked up, in transit, delivered — each one POSTed to you "
        "and signed, so you never poll.",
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


