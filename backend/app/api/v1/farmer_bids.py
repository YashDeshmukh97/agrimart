from uuid import UUID

from fastapi import APIRouter, Body, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.db.session import get_db
from app.models.user import User
from app.schemas.bid import (
    BidDecisionRequest,
    BidDetailResponse,
    BidStatus,
    BidSummaryResponse,
    CounterofferRequest,
)
from app.schemas.common import ErrorResponse, PaginatedResponse
from app.services import bid_service

router = APIRouter(prefix="/farmer/bids", tags=["Farmer Bidding & Negotiation"])


@router.get(
    "",
    response_model=PaginatedResponse[BidSummaryResponse],
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
    summary="List incoming bids on the authenticated farmer's crop listings",
)
def list_incoming_farmer_bids(
    status_filter: BidStatus | None = Query(default=None, alias="status"),
    search: str | None = Query(default=None, max_length=100),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=12, ge=1, le=50),
    current_user: User = Depends(require_roles("farmer")),
    db: Session = Depends(get_db),
) -> PaginatedResponse[BidSummaryResponse]:
    return bid_service.list_farmer_bids(
        db=db,
        farmer=current_user,
        status_filter=status_filter,
        search=search,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/{bid_id}",
    response_model=BidDetailResponse,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
    },
    summary="Inspect incoming bid detail and full negotiation history",
)
def get_farmer_bid_detail(
    bid_id: UUID,
    current_user: User = Depends(require_roles("farmer")),
    db: Session = Depends(get_db),
) -> BidDetailResponse:
    return bid_service.get_farmer_bid_detail(db, current_user, bid_id)


@router.post(
    "/{bid_id}/accept",
    response_model=BidDetailResponse,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
    },
    summary="Accept a buyer's bid or revised offer (records agreement without order creation)",
)
def accept_bid(
    bid_id: UUID,
    payload: BidDecisionRequest | None = Body(default=None),
    current_user: User = Depends(require_roles("farmer")),
    db: Session = Depends(get_db),
) -> BidDetailResponse:
    return bid_service.accept_bid_by_farmer(db, current_user, bid_id, payload)


@router.post(
    "/{bid_id}/reject",
    response_model=BidDetailResponse,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
    },
    summary="Reject an active bid on the farmer's listing",
)
def reject_bid(
    bid_id: UUID,
    payload: BidDecisionRequest | None = Body(default=None),
    current_user: User = Depends(require_roles("farmer")),
    db: Session = Depends(get_db),
) -> BidDetailResponse:
    return bid_service.reject_bid_by_farmer(db, current_user, bid_id, payload)


@router.post(
    "/{bid_id}/counteroffers",
    response_model=BidDetailResponse,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
    summary="Send a farmer counteroffer on an active buyer bid",
)
def send_farmer_counteroffer(
    bid_id: UUID,
    payload: CounterofferRequest,
    current_user: User = Depends(require_roles("farmer")),
    db: Session = Depends(get_db),
) -> BidDetailResponse:
    return bid_service.submit_farmer_counteroffer(db, current_user, bid_id, payload)
