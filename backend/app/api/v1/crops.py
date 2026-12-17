from uuid import UUID

from fastapi import APIRouter, Depends, File, Query, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.db.session import get_db
from app.models.user import User
from app.schemas.common import ErrorResponse, PaginatedResponse
from app.schemas.crop import (
    CropCreateRequest,
    CropImageUploadResponse,
    CropListingResponse,
    CropStatus,
    CropStatusUpdateRequest,
    CropUpdateRequest,
    FarmerDashboardSummaryResponse,
)
from app.schemas.profile import MessageResponse
from app.services import crop_service
from app.services.storage_service import get_crop_image_storage

router = APIRouter(prefix="/crops", tags=["Crop Management"])


@router.get(
    "/dashboard/summary",
    response_model=FarmerDashboardSummaryResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
    summary="Get real-time PostgreSQL KPIs and category breakdown for Farmer Dashboard",
)
def get_farmer_dashboard_summary(
    current_user: User = Depends(require_roles("farmer")),
    db: Session = Depends(get_db),
) -> FarmerDashboardSummaryResponse:
    return crop_service.get_farmer_dashboard_summary(db, current_user)


@router.get(
    "/my",
    response_model=PaginatedResponse[CropListingResponse],
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
    summary="List authenticated farmer's crop listings",
)
def list_my_crops(
    q: str | None = Query(default=None, max_length=100),
    category: str | None = Query(default=None, max_length=60),
    status_filter: CropStatus | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(require_roles("farmer")),
    db: Session = Depends(get_db),
) -> PaginatedResponse[CropListingResponse]:
    return crop_service.list_my_crops(
        db=db,
        farmer=current_user,
        q=q,
        category=category,
        status_filter=status_filter,
        page=page,
        page_size=page_size,
    )


@router.post(
    "/upload-image",
    response_model=CropImageUploadResponse,
    status_code=status.HTTP_201_CREATED,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        413: {"model": ErrorResponse},
        415: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
    summary="Upload a crop photo (JPEG, PNG, WebP up to 5 MB)",
)
async def upload_crop_image(
    file: UploadFile = File(...),
    _current_user: User = Depends(require_roles("farmer")),
) -> CropImageUploadResponse:
    data = await file.read()
    storage = get_crop_image_storage()
    url, content_type, size_bytes = storage.save_crop_image(data, file.content_type)
    return CropImageUploadResponse(url=url, content_type=content_type, size_bytes=size_bytes)


@router.get(
    "/uploads/{filename}",
    responses={404: {"model": ErrorResponse}},
    summary="Serve an uploaded crop photo",
)
def get_uploaded_crop_image(filename: str) -> FileResponse:
    storage = get_crop_image_storage()
    file_path = storage.resolve_crop_image_path(filename)
    return FileResponse(
        path=file_path,
        headers={"Cache-Control": "public, max-age=86400"},
    )


@router.post(
    "",
    response_model=CropListingResponse,
    status_code=status.HTTP_201_CREATED,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
    summary="Create a new crop listing",
)
def create_crop(
    payload: CropCreateRequest,
    current_user: User = Depends(require_roles("farmer")),
    db: Session = Depends(get_db),
) -> CropListingResponse:
    return crop_service.create_crop_listing(db, current_user, payload)


@router.get(
    "/{crop_id}",
    response_model=CropListingResponse,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
    },
    summary="Get a single crop listing by ID",
)
def get_crop(
    crop_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CropListingResponse:
    return crop_service.get_crop_listing(db, crop_id, current_user)


@router.put(
    "/{crop_id}",
    response_model=CropListingResponse,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
    summary="Update a farmer's crop listing",
)
def update_crop(
    crop_id: UUID,
    payload: CropUpdateRequest,
    current_user: User = Depends(require_roles("farmer")),
    db: Session = Depends(get_db),
) -> CropListingResponse:
    return crop_service.update_crop_listing(db, crop_id, current_user, payload)


@router.patch(
    "/{crop_id}/status",
    response_model=CropListingResponse,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
    },
    summary="Transition crop listing status (draft/active/archived)",
)
def update_crop_status(
    crop_id: UUID,
    payload: CropStatusUpdateRequest,
    current_user: User = Depends(require_roles("farmer")),
    db: Session = Depends(get_db),
) -> CropListingResponse:
    return crop_service.update_crop_status(db, crop_id, current_user, payload.status)


@router.delete(
    "/{crop_id}",
    response_model=MessageResponse,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
    },
    summary="Delete or archive a farmer's crop listing",
)
def delete_crop(
    crop_id: UUID,
    current_user: User = Depends(require_roles("farmer")),
    db: Session = Depends(get_db),
) -> MessageResponse:
    result = crop_service.delete_crop_listing(db, crop_id, current_user)
    return MessageResponse(**result)
