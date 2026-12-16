from datetime import datetime
import re
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.utils.validators import normalize_indian_phone

POSTAL_CODE_REGEX = re.compile(r"^[1-9][0-9]{5}$")

DeliveryMethod = Literal["buyer_pickup", "transporter_delivery"]
DeliveryStatus = Literal[
    "requested",
    "awaiting_transporter",
    "assigned",
    "pickup_scheduled",
    "ready_for_pickup",
    "picked_up",
    "in_transit",
    "delivery_attempted",
    "delivered",
    "completed",
    "cancelled",
    "failed",
]
DeliveryActorRole = Literal["buyer", "farmer", "transporter", "admin"]
TransporterVehicleType = Literal[
    "mini_truck", "pickup_van", "tractor_trolley", "heavy_truck", "tempo", "other"
]
TransporterAvailability = Literal["available", "busy", "offline"]
TransporterAccountStatus = Literal[
    "pending_verification", "active", "inactive", "suspended"
]
ProofType = Literal[
    "pickup_handover",
    "farmer_handover",
    "transporter_pickup",
    "delivery_proof",
    "buyer_receipt",
]


def _validate_postal_code(value: str) -> str:
    cleaned = value.strip()
    if not POSTAL_CODE_REGEX.match(cleaned):
        raise ValueError("Postal code must be a valid 6-digit Indian PIN code.")
    return cleaned


class BuyerAddressCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    label: str = Field(min_length=2, max_length=60)
    recipient_name: str = Field(min_length=2, max_length=120)
    recipient_phone: str = Field(min_length=10, max_length=15)
    address_line: str = Field(min_length=4, max_length=250)
    locality: str | None = Field(default=None, max_length=120)
    city: str = Field(min_length=2, max_length=100)
    district: str = Field(min_length=2, max_length=80)
    state: str = Field(min_length=2, max_length=80)
    postal_code: str = Field(min_length=6, max_length=6)
    delivery_instructions: str | None = Field(default=None, max_length=500)
    is_default: bool = False

    @field_validator("recipient_phone")
    @classmethod
    def check_phone(cls, value: str) -> str:
        return normalize_indian_phone(value)

    @field_validator("postal_code")
    @classmethod
    def check_pin(cls, value: str) -> str:
        return _validate_postal_code(value)


class BuyerAddressUpdateRequest(BuyerAddressCreateRequest):
    pass


class BuyerAddressResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    buyer_id: UUID
    label: str
    recipient_name: str
    recipient_phone: str
    address_line: str
    locality: str | None = None
    city: str
    district: str
    state: str
    postal_code: str
    delivery_instructions: str | None = None
    is_default: bool
    created_at: datetime
    updated_at: datetime


class InlineDeliveryAddressInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    label: str = Field(default="Delivery Destination", min_length=2, max_length=60)
    recipient_name: str = Field(min_length=2, max_length=120)
    recipient_phone: str = Field(min_length=10, max_length=15)
    address_line: str = Field(min_length=4, max_length=250)
    locality: str | None = Field(default=None, max_length=120)
    city: str = Field(min_length=2, max_length=100)
    district: str = Field(min_length=2, max_length=80)
    state: str = Field(min_length=2, max_length=80)
    postal_code: str = Field(min_length=6, max_length=6)
    delivery_instructions: str | None = Field(default=None, max_length=500)
    save_to_address_book: bool = False

    @field_validator("recipient_phone")
    @classmethod
    def check_phone(cls, value: str) -> str:
        return normalize_indian_phone(value)

    @field_validator("postal_code")
    @classmethod
    def check_pin(cls, value: str) -> str:
        return _validate_postal_code(value)


class CreateDeliveryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    delivery_method: DeliveryMethod
    address_id: UUID | None = None
    address: InlineDeliveryAddressInput | None = None
    scheduled_pickup_at: datetime | None = None
    scheduled_delivery_at: datetime | None = None
    delivery_instructions: str | None = Field(default=None, max_length=600)


class DeliveryScheduleRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scheduled_pickup_at: datetime
    scheduled_delivery_at: datetime | None = None
    note: str | None = Field(default=None, max_length=500)


class DeliveryActionNoteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    note: str | None = Field(default=None, max_length=500)
    reference_code: str | None = Field(default=None, max_length=120)


class DeliveryAttemptRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    outcome: Literal["attempted_failed", "permanently_failed"] = "attempted_failed"
    note: str = Field(min_length=3, max_length=500)


class DeliveryProofSubmitRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reference_code: str = Field(min_length=2, max_length=120)
    storage_reference: str | None = Field(default=None, max_length=300)
    note: str | None = Field(default=None, max_length=500)


class CancelDeliveryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str | None = Field(default=None, max_length=500)


class AdminCreateTransporterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: str = Field(min_length=2, max_length=120)
    phone: str = Field(min_length=10, max_length=15)
    email: EmailStr | None = None
    password: str = Field(min_length=8, max_length=128)
    state: str = Field(min_length=2, max_length=80)
    district: str = Field(min_length=2, max_length=80)
    village_or_city: str | None = Field(default=None, max_length=120)
    transport_business_name: str = Field(min_length=2, max_length=150)
    vehicle_type: TransporterVehicleType
    vehicle_registration_ref: str = Field(min_length=4, max_length=40)
    service_regions: list[str] = Field(default_factory=list, max_length=30)
    availability_status: TransporterAvailability = "available"
    activate_immediately: bool = False

    @field_validator("email", mode="before")
    @classmethod
    def empty_email_to_none(cls, value: str | None) -> str | None:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("phone")
    @classmethod
    def check_phone(cls, value: str) -> str:
        return normalize_indian_phone(value)


class AdminUpdateTransporterStatusRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    account_status: TransporterAccountStatus
    availability_status: TransporterAvailability | None = None
    note: str | None = Field(default=None, max_length=500)


class TransporterAvailabilityUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    availability_status: TransporterAvailability


class AdminAssignTransporterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    transporter_id: UUID
    scheduled_pickup_at: datetime | None = None
    scheduled_delivery_at: datetime | None = None
    note: str | None = Field(default=None, max_length=500)


class PickupAddressSnapshotSchema(BaseModel):
    contact_name: str
    address_line: str
    locality: str | None = None
    district: str
    state: str
    is_multi_origin: bool = False
    origin_districts: list[str] = Field(default_factory=list)


class DeliveryAddressSnapshotSchema(BaseModel):
    label: str | None = None
    recipient_name: str | None = None
    recipient_phone: str | None = None
    address_line: str
    locality: str | None = None
    city: str | None = None
    district: str
    state: str
    postal_code: str | None = None


class PublicTransporterSummary(BaseModel):
    user_id: UUID
    display_name: str
    transport_business_name: str
    vehicle_type: TransporterVehicleType
    vehicle_registration_ref: str
    service_regions: list[str] = Field(default_factory=list)
    availability_status: TransporterAvailability
    account_status: TransporterAccountStatus
    phone_number: str | None = None


class TransporterSummaryResponse(BaseModel):
    user_id: UUID
    display_name: str
    phone_number: str
    email: str | None = None
    transport_business_name: str
    vehicle_type: TransporterVehicleType
    vehicle_registration_ref: str
    service_regions: list[str] = Field(default_factory=list)
    availability_status: TransporterAvailability
    account_status: TransporterAccountStatus
    state: str
    district: str
    is_active: bool
    verified_at: datetime | None = None
    created_at: datetime


class DeliveryHistoryResponse(BaseModel):
    id: UUID
    delivery_id: UUID
    actor_role: DeliveryActorRole
    actor_name: str
    is_self: bool
    previous_status: str | None = None
    new_status: str
    event_type: str
    note: str | None = None
    created_at: datetime


class DeliveryProofResponse(BaseModel):
    id: UUID
    delivery_id: UUID
    actor_role: Literal["buyer", "farmer", "transporter"]
    uploaded_by_name: str
    proof_type: ProofType
    reference_code: str
    storage_reference: str | None = None
    note: str | None = None
    verification_status: Literal["recorded", "verified"]
    created_at: datetime


class DeliverySummaryResponse(BaseModel):
    id: UUID
    delivery_reference: str
    order_id: UUID
    order_number: str
    crop_name: str
    quantity: str
    unit: str
    order_status: str
    delivery_method: DeliveryMethod
    status: DeliveryStatus
    is_active_attempt: bool
    pickup_address_snapshot: PickupAddressSnapshotSchema
    delivery_address_snapshot: DeliveryAddressSnapshotSchema | None = None
    delivery_instructions: str | None = None
    scheduled_pickup_at: datetime | None = None
    scheduled_delivery_at: datetime | None = None
    transporter_acknowledged_at: datetime | None = None
    farmer_ready_at: datetime | None = None
    pickup_confirmed_at: datetime | None = None
    dispatched_at: datetime | None = None
    last_attempt_at: datetime | None = None
    delivered_at: datetime | None = None
    completed_at: datetime | None = None
    cancelled_at: datetime | None = None
    failed_at: datetime | None = None
    failure_reason: str | None = None
    cancellation_reason: str | None = None
    transporter: PublicTransporterSummary | None = None
    created_at: datetime
    updated_at: datetime


class DeliveryDetailResponse(DeliverySummaryResponse):
    history: list[DeliveryHistoryResponse] = Field(default_factory=list)
    proofs: list[DeliveryProofResponse] = Field(default_factory=list)


class AdminLogisticsDashboardResponse(BaseModel):
    total_deliveries: int
    pending_assignment: int
    assigned_deliveries: int
    in_transit_deliveries: int
    completed_deliveries: int
    failed_deliveries: int
    active_transporters: int
    pending_transporter_verification: int
