from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.db.session import get_db
from app.models.user import User
from app.schemas.common import ErrorResponse
from app.schemas.marketplace import (
    BuyerDashboardSummaryResponse,
    MarketplaceCropCardResponse,
)
from app.services import marketplace_service

router = APIRouter(prefix="/buyer", tags=["Buyer Dashboard"])


@router.get(
    "/dashboard/summary",
    response_model=BuyerDashboardSummaryResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
    summary="Get personalized Buyer Dashboard KPIs and marketplace snapshot",
)
def get_buyer_dashboard_summary(
    current_user: User = Depends(require_roles("buyer")),
    db: Session = Depends(get_db),
) -> BuyerDashboardSummaryResponse:
    return marketplace_service.get_buyer_dashboard_summary(db, current_user)


@router.get(
    "/dashboard/recent-crops",
    response_model=list[MarketplaceCropCardResponse],
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
    summary="List recently added eligible marketplace crops for Buyer Dashboard",
)
def get_buyer_recent_crops(
    limit: int = Query(default=6, ge=1, le=20),
    _current_user: User = Depends(require_roles("buyer")),
    db: Session = Depends(get_db),
) -> list[MarketplaceCropCardResponse]:
    return marketplace_service.get_buyer_recent_crops(db, limit=limit)
