"""Pydantic schemas for the user group (arch §21.2)."""

from __future__ import annotations

from pydantic import BaseModel, Field

from app.schemas.auth import Language


class UpdateProfileRequest(BaseModel):
    """PUT /users/me/profile (arch §21.2).

    ``home_locality_id`` is accepted and validated against the gazetteer
    (matrix §33.2: "states, cities, localities (validate)") but not
    persisted — the §8.1.2 ``user_profiles`` table has no locality column.
    """

    display_name: str = Field(min_length=1, max_length=120)
    phone: str | None = Field(
        default=None, max_length=20, pattern=r"^\+[1-9]\d{7,14}$"
    )  # E.164
    language: Language
    home_state_id: int | None = Field(default=None, ge=1)
    home_city_id: int | None = Field(default=None, ge=1)
    home_locality_id: int | None = Field(default=None, ge=1)


class WithdrawConsentRequest(BaseModel):
    """POST /consents/{purpose}/withdraw (arch §21.2)."""

    reason: str | None = Field(default=None, max_length=500)
