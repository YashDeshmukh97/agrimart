from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.db.session import get_db
from app.models.user import User
from app.schemas.common import ErrorResponse, PaginatedResponse
from app.schemas.mandi import (
    CSVImportSummaryResponse,
    DataGovSyncRequest,
    DataGovSyncResponse,
    FreshnessStatus,
    MandiCreateRequest,
    MandiPriceCreateRequest,
    MandiPriceResponse,
    MandiPriceSortBy,
    MandiPriceSummaryResponse,
    MandiResponse,
    MandiSortBy,
    PriceAlertCreateRequest,
    PriceAlertListResponse,
    PriceAlertResponse,
    PriceAlertUpdateRequest,
)
from app.services import mandi_service

router = APIRouter(tags=["Mandi Intelligence & Price Discovery"])


@router.get(
    "/mandis",
    response_model=PaginatedResponse[MandiResponse],
    summary="List registered APMC mandis with search, state/district filters, and pagination",
)
def get_mandis(
    search: str | None = Query(default=None, max_length=100),
    state: str | None = Query(default=None, max_length=80),
    district: str | None = Query(default=None, max_length=80),
    is_active: bool | None = Query(default=True),
    sort_by: MandiSortBy = Query(default="name_asc"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> PaginatedResponse[MandiResponse]:
    return mandi_service.list_mandis(
        db,
        search=search,
        state=state,
        district=district,
        is_active=is_active,
        sort_by=sort_by,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/mandi-prices",
    response_model=PaginatedResponse[MandiPriceResponse],
    responses={422: {"model": ErrorResponse}},
    summary="List mandi crop price records with provenance, freshness metadata, and filters",
)
def get_mandi_prices(
    crop_name: str | None = Query(default=None, max_length=100),
    variety: str | None = Query(default=None, max_length=100),
    mandi_id: UUID | None = Query(default=None),
    mandi_name: str | None = Query(default=None, max_length=150),
    state: str | None = Query(default=None, max_length=80),
    district: str | None = Query(default=None, max_length=80),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    include_demo: bool = Query(default=True),
    freshness: FreshnessStatus | None = Query(default=None),
    sort_by: MandiPriceSortBy = Query(default="date_desc"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> PaginatedResponse[MandiPriceResponse]:
    return mandi_service.list_mandi_prices(
        db,
        crop_name=crop_name,
        variety=variety,
        mandi_id=mandi_id,
        mandi_name=mandi_name,
        state=state,
        district=district,
        date_from=date_from,
        date_to=date_to,
        include_demo=include_demo,
        freshness=freshness,
        sort_by=sort_by,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/mandi-prices/summary",
    response_model=MandiPriceSummaryResponse,
    summary="Get real PostgreSQL mandi benchmark summary, historical trend, and APMC comparison",
)
def get_mandi_prices_summary(
    crop_name: str | None = Query(default=None, max_length=100),
    district: str | None = Query(default=None, max_length=80),
    include_demo: bool = Query(default=True),
    db: Session = Depends(get_db),
) -> MandiPriceSummaryResponse:
    return mandi_service.get_mandi_price_summary(
        db,
        crop_name=crop_name,
        district=district,
        include_demo=include_demo,
    )


@router.get(
    "/price-alerts",
    response_model=PriceAlertListResponse,
    responses={401: {"model": ErrorResponse}},
    summary="List current authenticated user's stored mandi price alerts",
)
def list_my_alerts(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PriceAlertListResponse:
    return mandi_service.list_my_price_alerts(db, current_user)


@router.post(
    "/price-alerts",
    response_model=PriceAlertResponse,
    status_code=status.HTTP_201_CREATED,
    responses={401: {"model": ErrorResponse}, 404: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
    summary="Create a mandi price alert scoped to the authenticated user",
)
def create_alert(
    payload: PriceAlertCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PriceAlertResponse:
    return mandi_service.create_price_alert(db, current_user, payload)


@router.patch(
    "/price-alerts/{alert_id}",
    response_model=PriceAlertResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
    summary="Update or toggle an owned price alert",
)
def update_alert(
    alert_id: UUID,
    payload: PriceAlertUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PriceAlertResponse:
    return mandi_service.update_price_alert(db, alert_id, current_user, payload)


@router.delete(
    "/price-alerts/{alert_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
    summary="Delete an owned price alert",
)
def delete_alert(
    alert_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    mandi_service.delete_price_alert(db, alert_id, current_user)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/admin/mandis",
    response_model=MandiResponse,
    status_code=status.HTTP_201_CREATED,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 409: {"model": ErrorResponse}},
    summary="Admin: Register a new APMC mandi directory entry",
)
def admin_create_mandi(
    payload: MandiCreateRequest,
    admin: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> MandiResponse:
    return mandi_service.create_mandi(db, admin=admin, payload=payload)


@router.post(
    "/admin/mandi-prices",
    response_model=MandiPriceResponse,
    status_code=status.HTTP_201_CREATED,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
    summary="Admin: Manually record or update a mandi crop price entry",
)
def admin_create_mandi_price(
    payload: MandiPriceCreateRequest,
    admin: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> MandiPriceResponse:
    return mandi_service.create_manual_mandi_price(db, admin=admin, payload=payload)


@router.post(
    "/admin/mandi-prices/import-csv",
    response_model=CSVImportSummaryResponse,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        413: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
    summary="Admin: Dry-run validate or transactionally import mandi prices from CSV",
)
async def admin_import_mandi_prices_csv(
    file: UploadFile = File(...),
    dry_run: bool = Form(default=True),
    confirmed_verified: bool = Form(default=False),
    admin: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> CSVImportSummaryResponse:
    raw = await file.read()
    return mandi_service.import_mandi_prices_csv(
        db,
        admin=admin,
        raw_bytes=raw,
        dry_run=dry_run,
        confirmed_verified=confirmed_verified,
    )


@router.post(
    "/admin/mandi-prices/sync-data-gov",
    response_model=DataGovSyncResponse,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        502: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
        504: {"model": ErrorResponse},
    },
    summary="Admin: Trigger verified data.gov.in Agmarknet daily mandi price sync",
)
def admin_sync_data_gov_prices(
    payload: DataGovSyncRequest,
    admin: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> DataGovSyncResponse:
    return mandi_service.sync_data_gov_mandi_prices(db, admin=admin, payload=payload)
