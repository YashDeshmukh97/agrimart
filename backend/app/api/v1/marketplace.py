from datetime import date
from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.common import ErrorResponse, PaginatedResponse
from app.schemas.marketplace import (
    MarketplaceCategorySummary,
    MarketplaceCropCardResponse,
    MarketplaceCropDetailResponse,
    MarketplaceSortBy,
)
from app.services import marketplace_service

router = APIRouter(prefix="/marketplace", tags=["Agricultural Marketplace"])


@router.get(
    "/crops",
    response_model=PaginatedResponse[MarketplaceCropCardResponse],
    responses={401: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
    summary="Search, filter, sort, and paginate active marketplace crop listings",
)
def list_marketplace_crops(
    search: str | None = Query(default=None, max_length=100),
    category: str | None = Query(default=None, max_length=60),
    min_price: Decimal | None = Query(default=None, ge=0),
    max_price: Decimal | None = Query(default=None, ge=0),
    min_quantity: Decimal | None = Query(default=None, ge=0),
    max_quantity: Decimal | None = Query(default=None, ge=0),
    location: str | None = Query(default=None, max_length=100),
    harvest_from: date | None = Query(default=None),
    harvest_to: date | None = Query(default=None),
    sort_by: MarketplaceSortBy = Query(default="newest"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=12, ge=1, le=50),
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedResponse[MarketplaceCropCardResponse]:
    return marketplace_service.list_marketplace_crops(
        db=db,
        search=search,
        category=category,
        min_price=min_price,
        max_price=max_price,
        min_quantity=min_quantity,
        max_quantity=max_quantity,
        location=location,
        harvest_from=harvest_from,
        harvest_to=harvest_to,
        sort_by=sort_by,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/categories",
    response_model=list[MarketplaceCategorySummary],
    responses={401: {"model": ErrorResponse}},
    summary="List active marketplace crop categories and aggregated supply counts",
)
def list_marketplace_categories(
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[MarketplaceCategorySummary]:
    return marketplace_service.get_marketplace_categories(db)


@router.get(
    "/crops/{crop_id}",
    response_model=MarketplaceCropDetailResponse,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
    summary="Retrieve active marketplace crop details with safe public farmer info",
)
def get_marketplace_crop_detail(
    crop_id: UUID,
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MarketplaceCropDetailResponse:
    return marketplace_service.get_marketplace_crop_detail(db, crop_id)
