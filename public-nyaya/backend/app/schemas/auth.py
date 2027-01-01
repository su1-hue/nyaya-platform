"""Pydantic schemas for the auth group (arch §21.1)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, EmailStr, Field

Role = Literal["citizen", "lawyer"]
Language = Literal["en", "ta", "fr", "hi"]
ConsentPurpose = Literal[
    "platform_terms", "ai_processing", "drive_access", "lawyer_contact", "marketing"
]


class ConsentGrant(BaseModel):
    purpose: ConsentPurpose
    granted: bool


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    language: Language
    role: Role
    terms_version_accepted: str = Field(min_length=1, max_length=16)
    consents: list[ConsentGrant] = Field(default_factory=list)


class RegisterResponse(BaseModel):
    user_id: str
    email_verified: bool
    verification_sent_at: str


class VerifyEmailRequest(BaseModel):
    token: str = Field(min_length=1, max_length=128)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class PasswordResetRequest(BaseModel):
    email: EmailStr


class PasswordResetConfirmRequest(BaseModel):
    token: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)
