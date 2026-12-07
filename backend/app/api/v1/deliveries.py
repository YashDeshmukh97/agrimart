from uuid import UUID

from fastapi import APIRouter, Body, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.db.session import get_db
from app.models.user import User
from app.schemas.common import ErrorResponse, PaginatedResponse
from app.schemas.logistics import (
    BuyerAddressCreateRequest,
    BuyerAddressResponse,
    BuyerAddressUpdateRequest,
    CancelDeliveryRequest,
    CreateDeliveryRequest,
    DeliveryActionNoteRequest,
    DeliveryDetailResponse,
    DeliveryHistoryResponse,
    DeliveryMethod,
    DeliveryScheduleRequest,
    DeliveryStatus,
    DeliverySummaryResponse,
)
from app.services import logistics_service

router = APIRouter(tags=["Logistics & Buyer Deliveries"])


@router.get(
    "/buyer/addresses",
    response_model=list[BuyerAddressResponse],
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
    summary="List saved buyer delivery addresses",
)
def list_buyer_addresses(
    current_user: User = Depends(require_roles("buyer")),
    db: Session = Depends(get_db),
) -> list[BuyerAddressResponse]:
    return logistics_service.list_buyer_addresses(db, current_user)


@router.post(
    "/buyer/addresses",
    response_model=BuyerAddressResponse,
    status_code=status.HTTP_201_CREATED,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
    summary="Save a buyer delivery address",
)
def create_buyer_address(
    payload: BuyerAddressCreateRequest,
    current_user: User = Depends(require_roles("buyer")),
    db: Session = Depends(get_db),
) -> BuyerAddressResponse:
    return logistics_service.create_buyer_address(db, current_user, payload)


@router.patch(
    "/buyer/addresses/{address_id}",
    response_model=BuyerAddressResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
    summary="Update a saved buyer delivery address",
)
def update_buyer_address(
    address_id: UUID,
    payload: BuyerAddressUpdateRequest,
    current_user: User = Depends(require_roles("buyer")),
    db: Session = Depends(get_db),
) -> BuyerAddressResponse:
    return logistics_service.update_buyer_address(db, current_user, address_id, payload)


@router.delete(
    "/buyer/addresses/{address_id}",
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
    summary="Delete a saved buyer delivery address",
)
def delete_buyer_address(
    address_id: UUID,
    current_user: User = Depends(require_roles("buyer")),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    return logistics_service.delete_buyer_address(db, current_user, address_id)


@router.post(
    "/orders/{order_id}/delivery",
    response_model=DeliveryDetailResponse,
    status_code=status.HTTP_201_CREATED,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
    summary="Configure pickup or transporter-assisted delivery for an order",
)
def create_order_delivery(
    order_id: UUID,
    payload: CreateDeliveryRequest,
    current_user: User = Depends(require_roles("buyer")),
    db: Session = Depends(get_db),
) -> DeliveryDetailResponse:
    return logistics_service.create_delivery_for_order(
        db,
        buyer=current_user,
        order_id=order_id,
        payload=payload,
    )


@router.get(
    "/deliveries/my",
    response_model=PaginatedResponse[DeliverySummaryResponse],
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
    summary="List authenticated buyer's deliveries",
)
def list_my_deliveries(
    status_filter: DeliveryStatus | None = Query(default=None, alias="status"),
    delivery_method: DeliveryMethod | None = Query(default=None),
    search: str | None = Query(default=None, max_length=100),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=12, ge=1, le=50),
    current_user: User = Depends(require_roles("buyer")),
    db: Session = Depends(get_db),
) -> PaginatedResponse[DeliverySummaryResponse]:
    return logistics_service.list_my_deliveries(
        db,
        buyer=current_user,
        status_filter=status_filter,
        method_filter=delivery_method,
        search=search,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/deliveries/{delivery_id}",
    response_model=DeliveryDetailResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
    summary="Get full delivery detail, schedule, timeline, and proofs (role-scoped)",
)
def get_delivery_detail(
    delivery_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DeliveryDetailResponse:
    return logistics_service.get_delivery_detail(db, user=current_user, delivery_id=delivery_id)


@router.get(
    "/deliveries/{delivery_id}/history",
    response_model=list[DeliveryHistoryResponse],
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
    summary="Get append-only chronological delivery event history",
)
def get_delivery_history(
    delivery_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[DeliveryHistoryResponse]:
    return logistics_service.get_delivery_history(db, user=current_user, delivery_id=delivery_id)


@router.patch(
    "/deliveries/{delivery_id}/schedule",
    response_model=DeliveryDetailResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 409: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
    summary="Reschedule pickup/delivery timestamps for an active delivery",
)
def reschedule_delivery(
    delivery_id: UUID,
    payload: DeliveryScheduleRequest,
    current_user: User = Depends(require_roles("buyer", "farmer", "transporter", "admin")),
    db: Session = Depends(get_db),
) -> DeliveryDetailResponse:
    return logistics_service.update_delivery_schedule(
        db, actor=current_user, delivery_id=delivery_id, payload=payload
    )


@router.post(
    "/deliveries/{delivery_id}/confirm-receipt",
    response_model=DeliveryDetailResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}},
    summary="Buyer confirms physical receipt and completes delivery & order",
)
def confirm_delivery_receipt(
    delivery_id: UUID,
    payload: DeliveryActionNoteRequest | None = Body(default=None),
    current_user: User = Depends(require_roles("buyer")),
    db: Session = Depends(get_db),
) -> DeliveryDetailResponse:
    return logistics_service.confirm_delivery_receipt(
        db, buyer=current_user, delivery_id=delivery_id, payload=payload
    )


@router.post(
    "/deliveries/{delivery_id}/cancel",
    response_model=DeliveryDetailResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}},
    summary="Cancel a pre-pickup delivery request without altering crop inventory",
)
def cancel_delivery(
    delivery_id: UUID,
    payload: CancelDeliveryRequest | None = Body(default=None),
    current_user: User = Depends(require_roles("buyer", "admin")),
    db: Session = Depends(get_db),
) -> DeliveryDetailResponse:
    return logistics_service.cancel_delivery(
        db, actor=current_user, delivery_id=delivery_id, payload=payload
    )
