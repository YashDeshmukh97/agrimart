from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.db.session import get_db
from app.models.user import User
from app.schemas.common import ErrorResponse, PaginatedResponse
from app.schemas.payment import PaymentStatus, PaymentSummaryResponse
from app.services import payment_service

router = APIRouter(prefix="/farmer/payments", tags=["Farmer Payment Visibility"])


@router.get(
    "",
    response_model=PaginatedResponse[PaymentSummaryResponse],
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
    summary="List payment statuses and refunds for authenticated farmer's orders",
)
def list_farmer_payments(
    order_id: UUID | None = Query(default=None),
    status_filter: PaymentStatus | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=12, ge=1, le=50),
    current_user: User = Depends(require_roles("farmer")),
    db: Session = Depends(get_db),
) -> PaginatedResponse[PaymentSummaryResponse]:
    return payment_service.list_farmer_payments(
        db,
        farmer=current_user,
        order_id=order_id,
        status_filter=status_filter,
        page=page,
        page_size=page_size,
    )
