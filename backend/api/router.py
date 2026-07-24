"""Top-level API router."""

from fastapi import APIRouter

from backend.api.routes.health import router as health_router
from backend.routers.auth import router as auth_router
from backend.routers.menu import menu_router, vendor_menu_router
from backend.routers.orders import router as orders_router
from backend.routers.predictions import router as predictions_router
from backend.routers.vendors import router as vendors_router

api_router = APIRouter()
api_router.include_router(health_router, tags=["system"])
api_router.include_router(auth_router)
api_router.include_router(menu_router)
api_router.include_router(vendor_menu_router)
api_router.include_router(orders_router)
api_router.include_router(predictions_router)
api_router.include_router(vendors_router)

