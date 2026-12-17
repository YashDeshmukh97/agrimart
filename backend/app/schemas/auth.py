from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.utils.validators import normalize_indian_phone


class RegisterRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    phone: str = Field(min_length=10, max_length=15)
    email: EmailStr | None = None
    password: str = Field(min_length=8, max_length=128)
    role: Literal["farmer", "buyer", "transporter"]
    preferred_language: Literal["en", "hi", "mr"] = "en"
    state: str = Field(min_length=2, max_length=80)
    district: str = Field(min_length=2, max_length=80)
    village_or_city: str | None = Field(default=None, max_length=120)
    business_name: str | None = Field(default=None, min_length=2, max_length=150)
    business_type: (
        Literal["wholesaler", "retailer", "processor", "exporter", "mandi_trader", "fpo_buyer"]
        | None
    ) = None

    @field_validator("email", mode="before")
    @classmethod
    def empty_email_to_none(cls, value: str | None) -> str | None:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value: str) -> str:
        return normalize_indian_phone(value)


class LoginRequest(BaseModel):
    identifier: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=8, max_length=128)


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=10)


class UserSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    full_name: str
    phone: str
    email: str | None = None
    role: Literal["farmer", "buyer", "transporter", "admin"]
    preferred_language: Literal["en", "hi", "mr"]
    verification_status: Literal["pending", "verified", "rejected"]
    state: str
    district: str
    village_or_city: str | None = None


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: Literal["bearer"] = "bearer"
    user: UserSummary
