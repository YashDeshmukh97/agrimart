from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.crop import CropCreateRequest, CropListingResponse, CropQualityGrade, CropUnit

LanguageCode = Literal["en", "hi", "mr"]
ResponseMode = Literal["gemini_ai", "rule_based_fallback"]


class AISessionCreateRequest(BaseModel):
    language: LanguageCode = "en"
    title: str | None = Field(default=None, min_length=1, max_length=140)


class AIChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    language: LanguageCode = "en"
    session_id: UUID | None = None


class QueryMyCropsArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: str | None = Field(default=None, max_length=30)
    category: str | None = Field(default=None, max_length=60)
    search: str | None = Field(default=None, max_length=100)
    limit: int = Field(default=10, ge=1, le=20)


class QueryMarketplaceListingsArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    crop_name: str | None = Field(default=None, max_length=100)
    category: str | None = Field(default=None, max_length=60)
    state: str | None = Field(default=None, max_length=80)
    district: str | None = Field(default=None, max_length=80)
    max_price: Decimal | None = Field(default=None, gt=0)
    limit: int = Field(default=10, ge=1, le=20)


class QueryMandiPricesArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    crop_name: str | None = Field(default=None, max_length=100)
    category: str | None = Field(default=None, max_length=60)
    state: str | None = Field(default=None, max_length=80)
    district: str | None = Field(default=None, max_length=80)
    days: int = Field(default=30, ge=1, le=365)
    limit: int = Field(default=15, ge=1, le=20)


class QueryBuyerDemandArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    crop_name: str | None = Field(default=None, max_length=100)
    category: str | None = Field(default=None, max_length=60)
    district: str | None = Field(default=None, max_length=80)
    limit: int = Field(default=10, ge=1, le=20)


class QueryGroupPoolsArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    crop_name: str | None = Field(default=None, max_length=100)
    state: str | None = Field(default=None, max_length=80)
    district: str | None = Field(default=None, max_length=80)
    status: str | None = Field(default=None, max_length=20)
    limit: int = Field(default=10, ge=1, le=20)


class QueryMyAccountSummaryArgs(BaseModel):
    model_config = ConfigDict(extra="ignore")


class PrepareCropListingDraftArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    crop_name: str | None = Field(default=None, max_length=100)
    category: str | None = Field(default=None, max_length=60)
    variety: str | None = Field(default=None, max_length=100)
    quantity: Decimal | None = None
    unit: CropUnit | None = None
    min_price_per_unit: Decimal | None = None
    quality_grade: CropQualityGrade | None = None
    harvest_date: date | None = None
    available_until: date | None = None
    description: str | None = Field(default=None, max_length=2000)
    state: str | None = Field(default=None, max_length=80)
    district: str | None = Field(default=None, max_length=80)
    status: Literal["draft", "active"] = "active"


class AIDataSourceItem(BaseModel):
    tool: str
    source_table: str
    record_count: int
    available: bool
    contains_demo_data: bool = False


class ChatMessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    session_id: UUID
    sender: Literal["user", "assistant"]
    content: str
    language: LanguageCode
    tool_calls_used: list[str] = Field(default_factory=list)
    data_sources: list[dict[str, Any]] = Field(default_factory=list)
    contains_demo_data: bool
    response_mode: ResponseMode = "gemini_ai"
    fallback_reason: str | None = None
    created_at: datetime

    @model_validator(mode="before")
    @classmethod
    def _extract_provenance(cls, value: Any) -> Any:
        raw_sources = (
            value.get("data_sources")
            if isinstance(value, dict)
            else getattr(value, "data_sources", None)
        ) or []
        mode: ResponseMode = "gemini_ai"
        reason: str | None = None
        for item in raw_sources:
            if isinstance(item, dict) and item.get("response_mode") == "rule_based_fallback":
                mode = "rule_based_fallback"
                raw_reason = item.get("fallback_reason")
                if isinstance(raw_reason, str) and raw_reason.strip():
                    reason = raw_reason.strip()
                break

        if isinstance(value, dict):
            updated = dict(value)
            updated.setdefault("response_mode", mode)
            updated.setdefault("fallback_reason", reason)
            return updated

        return {
            "id": getattr(value, "id"),
            "session_id": getattr(value, "session_id"),
            "sender": getattr(value, "sender"),
            "content": getattr(value, "content"),
            "language": getattr(value, "language"),
            "tool_calls_used": list(getattr(value, "tool_calls_used", None) or []),
            "data_sources": list(raw_sources),
            "contains_demo_data": bool(getattr(value, "contains_demo_data", False)),
            "response_mode": mode,
            "fallback_reason": reason,
            "created_at": getattr(value, "created_at"),
        }


class ChatSessionSummaryResponse(BaseModel):
    id: UUID
    title: str
    language: LanguageCode
    message_count: int
    last_message_preview: str | None = None
    created_at: datetime
    updated_at: datetime


class ChatSessionListResponse(BaseModel):
    configured: bool
    model: str
    items: list[ChatSessionSummaryResponse]


class ChatSessionDetailResponse(BaseModel):
    configured: bool
    model: str
    session: ChatSessionSummaryResponse
    messages: list[ChatMessageResponse]


class AIChatResponse(BaseModel):
    session: ChatSessionSummaryResponse
    user_message: ChatMessageResponse
    assistant_message: ChatMessageResponse
    pending_crop_draft: CropCreateRequest | None = None
    model: str
    response_mode: ResponseMode = "gemini_ai"
    fallback_reason: str | None = None


class AIConfirmCropResponse(BaseModel):
    session: ChatSessionSummaryResponse
    crop: CropListingResponse
    assistant_message: ChatMessageResponse
