from fastapi import APIRouter

from app.api.v1 import (
    admin,
    admin_logistics,
    auth,
    bids,
    buyer,
    crops,
    deliveries,
    farmer_bids,
    farmer_deliveries,
    farmer_orders,
    farmer_payments,
    health,
    marketplace,
    notifications,
    orders,
    payments,
    profile,
    transporter_deliveries,
)
from app.api.v1.stubs import build_module_foundation_routers

api_v1_router = APIRouter()
api_v1_router.include_router(health.router)
api_v1_router.include_router(auth.router)
api_v1_router.include_router(profile.router)
api_v1_router.include_router(crops.router)
api_v1_router.include_router(marketplace.router)
api_v1_router.include_router(buyer.router)
api_v1_router.include_router(bids.router)
api_v1_router.include_router(farmer_bids.router)
api_v1_router.include_router(orders.router)
api_v1_router.include_router(farmer_orders.router)
api_v1_router.include_router(payments.router)
api_v1_router.include_router(farmer_payments.router)
api_v1_router.include_router(deliveries.router)
api_v1_router.include_router(farmer_deliveries.router)
api_v1_router.include_router(transporter_deliveries.router)
api_v1_router.include_router(admin.router)
api_v1_router.include_router(admin_logistics.router)
api_v1_router.include_router(notifications.router)

for module_router in build_module_foundation_routers():
    api_v1_router.include_router(module_router)
