from fastapi import APIRouter, status

from app.core.exceptions import AppException
from app.schemas.common import ErrorResponse

MODULE_ROUTER_SPECS: list[tuple[str, str, int]] = [
    ("/pools", "Group Selling", 6),
    ("/mandis", "Mandi Directory", 8),
    ("/mandi-prices", "Mandi Price Intelligence", 8),
    ("/price-alerts", "Price Alerts", 8),
    ("/ai", "Kisan Sahayak AI", 9),
]


def build_module_foundation_routers() -> list[APIRouter]:
    """Build parameterized router registrations for upcoming Phases 4-10 modules."""
    routers: list[APIRouter] = []

    for prefix, tag, target_phase in MODULE_ROUTER_SPECS:
        module_router = APIRouter(prefix=prefix, tags=[tag])

        def _make_handler(mod_prefix: str, mod_tag: str, phase: int):
            def _not_implemented() -> dict[str, str]:
                raise AppException(
                    detail=f"{mod_tag} endpoints under /api/v1{mod_prefix} are scheduled for Phase {phase}.",
                    code=f"NOT_IMPLEMENTED_PHASE_{phase}",
                    status_code=status.HTTP_501_NOT_IMPLEMENTED,
                )

            return _not_implemented

        module_router.add_api_route(
            "",
            _make_handler(prefix, tag, target_phase),
            methods=["GET"],
            responses={501: {"model": ErrorResponse}},
            summary=f"{tag} module foundation (Phase {target_phase})",
        )
        routers.append(module_router)

    return routers
