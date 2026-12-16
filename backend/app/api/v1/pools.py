from uuid import UUID

from fastapi import APIRouter, Body, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_optional_current_user, require_roles
from app.db.session import get_db
from app.models.user import User
from app.schemas.common import ErrorResponse, PaginatedResponse
from app.schemas.pool import (
    AllocationPayoutStatus,
    AllocationSettleRequest,
    GroupOrderAllocationResponse,
    GroupPoolDetailResponse,
    GroupPoolSummaryResponse,
    PoolAcceptBidRequest,
    PoolActionNoteRequest,
    PoolCreateRequest,
    PoolJoinRequest,
    PoolModerationRequest,
    PoolModerationStatus,
    PoolPlaceBidRequest,
    PoolSortBy,
    PoolStatus,
    PoolUpdateBidRequest,
    PoolWithdrawRequest,
)
from app.services import pool_service

router = APIRouter(tags=["Group Selling"])


@router.get(
    "/pools",
    response_model=PaginatedResponse[GroupPoolSummaryResponse],
    responses={422: {"model": ErrorResponse}},
    summary="Discover eligible collective selling pools with SQL filtering and pagination",
)
def list_pools(
    search: str | None = Query(default=None, max_length=100),
    crop_name: str | None = Query(default=None, max_length=80),
    category: str | None = Query(default=None, max_length=60),
    state: str | None = Query(default=None, max_length=80),
    district: str | None = Query(default=None, max_length=80),
    status_filter: PoolStatus | None = Query(default=None, alias="status"),
    open_for_bids: bool = Query(default=False),
    sort_by: PoolSortBy = Query(default="newest"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=12, ge=1, le=50),
    viewer: User | None = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
) -> PaginatedResponse[GroupPoolSummaryResponse]:
    return pool_service.list_pools(
        db,
        viewer=viewer,
        search=search,
        crop_name=crop_name,
        category=category,
        state=state,
        district=district,
        status_filter=status_filter,
        open_for_bids=open_for_bids,
        sort_by=sort_by,
        page=page,
        page_size=page_size,
    )


@router.post(
    "/pools",
    response_model=GroupPoolDetailResponse,
    status_code=status.HTTP_201_CREATED,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
    summary="Create a new collective selling pool (farmer only)",
)
def create_pool(
    payload: PoolCreateRequest,
    current_user: User = Depends(require_roles("farmer")),
    db: Session = Depends(get_db),
) -> GroupPoolDetailResponse:
    return pool_service.create_pool(db, creator=current_user, payload=payload)


@router.get(
    "/pools/my",
    response_model=PaginatedResponse[GroupPoolSummaryResponse],
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
    summary="List pools created by or joined by the authenticated farmer",
)
def list_my_pools(
    status_filter: PoolStatus | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=12, ge=1, le=50),
    current_user: User = Depends(require_roles("farmer")),
    db: Session = Depends(get_db),
) -> PaginatedResponse[GroupPoolSummaryResponse]:
    return pool_service.list_my_pools(
        db,
        farmer=current_user,
        status_filter=status_filter,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/pools/allocations/my",
    response_model=PaginatedResponse[GroupOrderAllocationResponse],
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
    summary="List the authenticated farmer's collective order pro-rata allocations and payout statuses",
)
def list_my_allocations(
    payout_status: AllocationPayoutStatus | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=50),
    current_user: User = Depends(require_roles("farmer")),
    db: Session = Depends(get_db),
) -> PaginatedResponse[GroupOrderAllocationResponse]:
    return pool_service.list_my_allocations(
        db,
        farmer=current_user,
        payout_status=payout_status,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/pools/{pool_id}",
    response_model=GroupPoolDetailResponse,
    responses={404: {"model": ErrorResponse}},
    summary="Get group selling pool details with role-aware privacy filtering",
)
def get_pool_detail(
    pool_id: UUID,
    viewer: User | None = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
) -> GroupPoolDetailResponse:
    return pool_service.get_pool_detail(db, pool_id=pool_id, viewer=viewer)


@router.post(
    "/pools/{pool_id}/join",
    response_model=GroupPoolDetailResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}},
    summary="Contribute an eligible active crop listing to a selling pool",
)
def join_pool(
    pool_id: UUID,
    payload: PoolJoinRequest,
    current_user: User = Depends(require_roles("farmer")),
    db: Session = Depends(get_db),
) -> GroupPoolDetailResponse:
    return pool_service.join_pool(db, pool_id=pool_id, farmer=current_user, payload=payload)


@router.post(
    "/pools/{pool_id}/withdraw",
    response_model=GroupPoolDetailResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}},
    summary="Withdraw from a selling pool before lock and restore listing stock",
)
def withdraw_from_pool(
    pool_id: UUID,
    payload: PoolWithdrawRequest | None = Body(default=None),
    current_user: User = Depends(require_roles("farmer")),
    db: Session = Depends(get_db),
) -> GroupPoolDetailResponse:
    return pool_service.withdraw_from_pool(db, pool_id=pool_id, farmer=current_user, payload=payload)


@router.post(
    "/pools/{pool_id}/open",
    response_model=GroupPoolDetailResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 409: {"model": ErrorResponse}},
    summary="Publish a draft pool so eligible farmers can contribute",
)
def open_pool(
    pool_id: UUID,
    current_user: User = Depends(require_roles("farmer", "admin")),
    db: Session = Depends(get_db),
) -> GroupPoolDetailResponse:
    return pool_service.open_pool(db, pool_id=pool_id, actor=current_user)


@router.post(
    "/pools/{pool_id}/lock",
    response_model=GroupPoolDetailResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 409: {"model": ErrorResponse}},
    summary="Lock pool contributions before collective buyer negotiation",
)
def lock_pool(
    pool_id: UUID,
    current_user: User = Depends(require_roles("farmer", "admin")),
    db: Session = Depends(get_db),
) -> GroupPoolDetailResponse:
    return pool_service.lock_pool(db, pool_id=pool_id, actor=current_user)


@router.post(
    "/pools/{pool_id}/open-bidding",
    response_model=GroupPoolDetailResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 409: {"model": ErrorResponse}},
    summary="Confirm contributions and open pool for collective buyer bids",
)
def open_pool_bidding(
    pool_id: UUID,
    current_user: User = Depends(require_roles("farmer", "admin")),
    db: Session = Depends(get_db),
) -> GroupPoolDetailResponse:
    return pool_service.open_pool_bidding(db, pool_id=pool_id, actor=current_user)


@router.post(
    "/pools/{pool_id}/cancel",
    response_model=GroupPoolDetailResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 409: {"model": ErrorResponse}},
    summary="Cancel an unallocated selling pool and restore member crop quantities",
)
def cancel_pool(
    pool_id: UUID,
    payload: PoolActionNoteRequest | None = Body(default=None),
    current_user: User = Depends(require_roles("farmer", "admin")),
    db: Session = Depends(get_db),
) -> GroupPoolDetailResponse:
    return pool_service.cancel_pool(db, pool_id=pool_id, actor=current_user, payload=payload)


@router.post(
    "/pools/{pool_id}/complete",
    response_model=GroupPoolDetailResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 409: {"model": ErrorResponse}},
    summary="Mark pool completed once all linked collective orders are completed",
)
def complete_pool(
    pool_id: UUID,
    current_user: User = Depends(require_roles("farmer", "admin")),
    db: Session = Depends(get_db),
) -> GroupPoolDetailResponse:
    return pool_service.complete_pool(db, pool_id=pool_id, actor=current_user)


@router.post(
    "/pools/{pool_id}/bids",
    response_model=GroupPoolDetailResponse,
    status_code=status.HTTP_201_CREATED,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 409: {"model": ErrorResponse}},
    summary="Place a collective buyer bid on an eligible selling pool",
)
def place_pool_bid(
    pool_id: UUID,
    payload: PoolPlaceBidRequest,
    current_user: User = Depends(require_roles("buyer")),
    db: Session = Depends(get_db),
) -> GroupPoolDetailResponse:
    return pool_service.place_pool_bid(db, pool_id=pool_id, buyer=current_user, payload=payload)


@router.patch(
    "/pools/{pool_id}/bids/{bid_id}",
    response_model=GroupPoolDetailResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}},
    summary="Update the authenticated buyer's active bid on a selling pool",
)
def update_pool_bid(
    pool_id: UUID,
    bid_id: UUID,
    payload: PoolUpdateBidRequest,
    current_user: User = Depends(require_roles("buyer")),
    db: Session = Depends(get_db),
) -> GroupPoolDetailResponse:
    return pool_service.update_pool_bid(
        db, pool_id=pool_id, bid_id=bid_id, buyer=current_user, payload=payload
    )


@router.post(
    "/pools/{pool_id}/bids/{bid_id}/withdraw",
    response_model=GroupPoolDetailResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}},
    summary="Withdraw the authenticated buyer's pending bid from a selling pool",
)
def withdraw_pool_bid(
    pool_id: UUID,
    bid_id: UUID,
    current_user: User = Depends(require_roles("buyer")),
    db: Session = Depends(get_db),
) -> GroupPoolDetailResponse:
    return pool_service.withdraw_pool_bid(db, pool_id=pool_id, bid_id=bid_id, buyer=current_user)


@router.post(
    "/pools/{pool_id}/bids/{bid_id}/accept",
    response_model=GroupPoolDetailResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}},
    summary="Accept a buyer bid, create the collective order, and persist pro-rata farmer allocations",
)
def accept_pool_bid(
    pool_id: UUID,
    bid_id: UUID,
    payload: PoolAcceptBidRequest | None = Body(default=None),
    current_user: User = Depends(require_roles("farmer", "admin")),
    db: Session = Depends(get_db),
) -> GroupPoolDetailResponse:
    return pool_service.accept_pool_bid(
        db, pool_id=pool_id, bid_id=bid_id, actor=current_user, payload=payload
    )


@router.get(
    "/admin/pools",
    response_model=PaginatedResponse[GroupPoolSummaryResponse],
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
    summary="Admin view of all selling pools including moderated and draft pools",
)
def admin_list_pools(
    moderation_status: PoolModerationStatus | None = Query(default=None),
    status_filter: PoolStatus | None = Query(default=None, alias="status"),
    search: str | None = Query(default=None, max_length=100),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=50),
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> PaginatedResponse[GroupPoolSummaryResponse]:
    return pool_service.list_admin_pools(
        db,
        admin=current_user,
        moderation_status=moderation_status,
        status_filter=status_filter,
        search=search,
        page=page,
        page_size=page_size,
    )


@router.post(
    "/admin/pools/{pool_id}/moderate",
    response_model=GroupPoolDetailResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
    summary="Moderate a selling pool (clear, flag, under_review, archive) with audit log",
)
def admin_moderate_pool(
    pool_id: UUID,
    payload: PoolModerationRequest,
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> GroupPoolDetailResponse:
    return pool_service.moderate_pool(
        db, pool_id=pool_id, admin=current_user, payload=payload
    )


@router.get(
    "/admin/pools/allocations",
    response_model=PaginatedResponse[GroupOrderAllocationResponse],
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
    summary="List collective farmer order allocations and manual settlement states",
)
def admin_list_allocations(
    payout_status: AllocationPayoutStatus | None = Query(default=None),
    pool_id: UUID | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=50),
    _current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> PaginatedResponse[GroupOrderAllocationResponse]:
    return pool_service.list_admin_allocations(
        db,
        payout_status=payout_status,
        pool_id=pool_id,
        page=page,
        page_size=page_size,
    )


@router.post(
    "/admin/pools/allocations/{allocation_id}/settle",
    response_model=GroupOrderAllocationResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}},
    summary="Record manual settlement verification for a paid collective farmer allocation",
)
def admin_settle_allocation(
    allocation_id: UUID,
    payload: AllocationSettleRequest,
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> GroupOrderAllocationResponse:
    return pool_service.settle_allocation_manually(
        db, allocation_id=allocation_id, admin=current_user, payload=payload
    )
