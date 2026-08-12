"""Pydantic schemas shared by both portals' email-verification endpoints."""
from __future__ import annotations

from pydantic import BaseModel, Field


class VerifyEmailRequest(BaseModel):
    """The token out of the link, POSTed by the page the link lands on.

    A POST rather than a GET on the link itself: the token would otherwise sit
    in the browser's history, the referrer of every asset on that page, and the
    static host's access log.
    """

    token: str = Field(min_length=16, max_length=512)


class VerificationSentResponse(BaseModel):
    """Enough for the dashboard to say what just happened, and where to look."""

    email: str
    expires_in_hours: int
