from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


class FarmerProfileData(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    farm_size_acres: Decimal | None = Field(default=None, ge=0)
    primary_crops: list[str] = Field(default_factory=list)
    fpo_name: str | None = Field(default=None, max_length=150)
    upi_id: str | None = Field(default=None, max_length=100)
    bank_account_last4: str | None = Field(default=None, min_length=4, max_length=4)
    kyc_doc_ref: str | None = Field(default=None, max_length=100)


class BuyerProfileData(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    business_name: str = Field(min_length=2, max_length=150)
    business_type: Literal[
        "wholesaler", "retailer", "processor", "exporter", "mandi_trader", "fpo_buyer"
    ]
    gst_number: str | None = Field(default=None, max_length=20)
    mandi_license_no: str | None = Field(default=None, max_length=60)
    preferred_categories: list[str] = Field(default_factory=list)


class TransporterProfileData(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    display_name: str
    phone_number: str
    transport_business_name: str
    vehicle_type: Literal["mini_truck", "pickup_van", "tractor_trolley", "heavy_truck", "tempo", "other"]
    vehicle_registration_ref: str
    service_regions: list[str] = Field(default_factory=list)
    availability_status: Literal["available", "busy", "offline"]
    account_status: Literal["pending_verification", "active", "inactive", "suspended"]
    verified_at: datetime | None = None


class ProfileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    full_name: str
    phone: str
    email: str | None = None
    role: Literal["farmer", "buyer", "transporter", "admin"]
    preferred_language: Literal["en", "hi", "mr"]
    state: str
    district: str
    village_or_city: str | None = None
    address: str | None = None
    latitude: Decimal | None = None
    longitude: Decimal | None = None
    verification_status: Literal["pending", "verified", "rejected"]
    farmer_profile: FarmerProfileData | None = None
    buyer_profile: BuyerProfileData | None = None
    transporter_profile: TransporterProfileData | None = None


class ProfileUpdateRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    email: EmailStr | None = None
    preferred_language: Literal["en", "hi", "mr"]
    state: str = Field(min_length=2, max_length=80)
    district: str = Field(min_length=2, max_length=80)
    village_or_city: str | None = Field(default=None, max_length=120)
    address: str | None = None
    latitude: Decimal | None = Field(default=None, ge=-90, le=90)
    longitude: Decimal | None = Field(default=None, ge=-180, le=180)

    @field_validator("email", mode="before")
    @classmethod
    def empty_email_to_none(cls, value: str | None) -> str | None:
        if isinstance(value, str) and not value.strip():
            return None
        return value.strip() if isinstance(value, str) else value


class PasswordChangeRequest(BaseModel):
    current_password: str = Field(min_length=8, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


class MessageResponse(BaseModel):
    message: str
