from uuid import UUID

from fastapi import APIRouter, Body, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.db.session import get_db
from app.models.user import User
from app.schemas.bid import (
    BidDecisionRequest,
    BidDetailResponse,
    BidNegotiationResponse,
    BidStatus,
    BidSummaryResponse,
    CounterofferRequest,
    PlaceBidRequest,
)
from app.schemas.common import ErrorResponse, PaginatedResponse
from app.services import bid_service

router = APIRouter(prefix="/bids", tags=["Bidding & Negotiation"])


@router.post(
    "",
    response_model=BidDetailResponse,
    status_code=status.HTTP_201_CREATED,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
    summary="Place a new buyer bid on an active crop listing",
)
def place_bid(
    payload: PlaceBidRequest,
    current_user: User = Depends(require_roles("buyer")),
    db: Session = Depends(get_db),
) -> BidDetailResponse:
    return bid_service.place_bid(db, current_user, payload)


@router.get(
    "/my",
    response_model=PaginatedResponse[BidSummaryResponse],
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
    summary="List authenticated buyer's bids with status and search filters",
)
def list_my_bids(
    status_filter: BidStatus | None = Query(default=None, alias="status"),
    search: str | None = Query(default=None, max_length=100),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=12, ge=1, le=50),
    current_user: User = Depends(require_roles("buyer")),
    db: Session = Depends(get_db),
) -> PaginatedResponse[BidSummaryResponse]:
    return bid_service.list_buyer_bids(
        db=db,
        buyer=current_user,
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
    summary="Get full bid detail and chronological negotiation history for buyer",
)
def get_my_bid_detail(
    bid_id: UUID,
    current_user: User = Depends(require_roles("buyer")),
    db: Session = Depends(get_db),
) -> BidDetailResponse:
    return bid_service.get_buyer_bid_detail(db, current_user, bid_id)


@router.get(
    "/{bid_id}/history",
    response_model=list[BidNegotiationResponse],
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
    },
    summary="Get immutable chronological negotiation history for bid participants",
)
def get_bid_history(
    bid_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[BidNegotiationResponse]:
    return bid_service.get_bid_history(db, current_user, bid_id)


@router.post(
    "/{bid_id}/withdraw",
    response_model=BidDetailResponse,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
    },
    summary="Withdraw an active buyer bid",
)
def withdraw_bid(
    bid_id: UUID,
    payload: BidDecisionRequest | None = Body(default=None),
    current_user: User = Depends(require_roles("buyer")),
    db: Session = Depends(get_db),
) -> BidDetailResponse:
    return bid_service.withdraw_bid(db, current_user, bid_id, payload)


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
    summary="Submit a buyer revised offer in response to a farmer counteroffer",
)
def submit_buyer_counteroffer(
    bid_id: UUID,
    payload: CounterofferRequest,
    current_user: User = Depends(require_roles("buyer")),
    db: Session = Depends(get_db),
) -> BidDetailResponse:
    return bid_service.submit_buyer_counteroffer(db, current_user, bid_id, payload)


@router.post(
    "/{bid_id}/counteroffers/{negotiation_id}/accept",
    response_model=BidDetailResponse,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
    },
    summary="Accept an active farmer counteroffer",
)
def accept_farmer_counteroffer(
    bid_id: UUID,
    negotiation_id: UUID,
    payload: BidDecisionRequest | None = Body(default=None),
    current_user: User = Depends(require_roles("buyer")),
    db: Session = Depends(get_db),
) -> BidDetailResponse:
    return bid_service.accept_farmer_counteroffer(
        db, current_user, bid_id, negotiation_id, payload
    )


@router.post(
    "/{bid_id}/counteroffers/{negotiation_id}/reject",
    response_model=BidDetailResponse,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
    },
    summary="Reject an active farmer counteroffer",
)
def reject_farmer_counteroffer(
    bid_id: UUID,
    negotiation_id: UUID,
    payload: BidDecisionRequest | None = Body(default=None),
    current_user: User = Depends(require_roles("buyer")),
    db: Session = Depends(get_db),
) -> BidDetailResponse:
    return bid_service.reject_farmer_counteroffer(
        db, current_user, bid_id, negotiation_id, payload
    )
