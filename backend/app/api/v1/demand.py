from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.db.session import get_db
from app.models.user import User
from app.schemas.common import ErrorResponse
from app.schemas.demand import (
    BuyerDemandInsightsResponse,
    DemandSortBy,
    FarmerDemandSummaryResponse,
)
from app.services import demand_service

router = APIRouter(prefix="/demand", tags=["Buyer Demand & Market Discovery"])


@router.get(
    "/insights",
    response_model=BuyerDemandInsightsResponse,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
    summary="Get real SQL-aggregated buyer demand insights, regional interest, and farmer matches",
)
def get_buyer_demand_insights(
    crop_name: str | None = Query(default=None, max_length=100),
    category: str | None = Query(default=None, max_length=60),
    variety: str | None = Query(default=None, max_length=100),
    state: str | None = Query(default=None, max_length=80),
    district: str | None = Query(default=None, max_length=80),
    period_days: int = Query(default=30, ge=1, le=365),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    sort_by: DemandSortBy = Query(default="demand_score"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=50),
    current_user: User = Depends(require_roles("farmer", "admin")),
    db: Session = Depends(get_db),
) -> BuyerDemandInsightsResponse:
    return demand_service.get_buyer_demand_insights(
        db,
        current_user,
        crop_name=crop_name,
        category=category,
        variety=variety,
        state=state,
        district=district,
        period_days=period_days,
        date_from=date_from,
        date_to=date_to,
        sort_by=sort_by,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/summary",
    response_model=FarmerDemandSummaryResponse,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
    },
    summary="Get concise PostgreSQL buyer demand summary for Farmer Dashboard",
)
def get_farmer_demand_summary(
    period_days: int = Query(default=30, ge=1, le=365),
    current_user: User = Depends(require_roles("farmer", "admin")),
    db: Session = Depends(get_db),
) -> FarmerDemandSummaryResponse:
    return demand_service.get_farmer_demand_summary(
        db, current_user, period_days=period_days
    )
