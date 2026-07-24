"""Public menu and authenticated vendor menu-management endpoints."""

from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from backend.database.session import get_db_session
from backend.models.student import Student
from backend.schemas.menu import MenuAvailabilityUpdate, MenuItemCreate, MenuItemResponse, MenuItemUpdate
from backend.services.menu_service import MenuService
from backend.utils.security import get_current_student

menu_router = APIRouter(prefix="/menu", tags=["menu"])
vendor_menu_router = APIRouter(prefix="/vendor/menu", tags=["vendor menu"])
VendorIdHeader = Annotated[int, Header(alias="X-Vendor-ID", gt=0, description="ID of a stall owned by the caller")]


@menu_router.get("", response_model=list[MenuItemResponse], summary="List available menu items")
async def list_menu(
    session: AsyncSession = Depends(get_db_session),
    search: str | None = Query(default=None, min_length=1, examples=["burger"]),
    category: str | None = Query(default=None, min_length=1, examples=["Snacks"]),
    min_price: Decimal | None = Query(default=None, gt=0, examples=[30]),
    max_price: Decimal | None = Query(default=None, gt=0, examples=[100]),
) -> list[MenuItemResponse]:
    """Search and filter publicly visible, available menu items."""
    return [MenuItemResponse.model_validate(item) for item in await MenuService(session).list_available(search=search, category=category, min_price=min_price, max_price=max_price)]


@menu_router.get("/item/{item_id}", response_model=MenuItemResponse, summary="Get an available menu item")
async def get_menu_item(item_id: int, session: AsyncSession = Depends(get_db_session)) -> MenuItemResponse:
    """Return one available menu item."""
    return MenuItemResponse.model_validate(await MenuService(session).get_available_item(item_id))


@menu_router.get("/{stall_id}", response_model=list[MenuItemResponse], summary="List an available stall menu")
async def get_stall_menu(stall_id: int, session: AsyncSession = Depends(get_db_session)) -> list[MenuItemResponse]:
    """Return all currently available items for a vendor/stall ID."""
    items = await MenuService(session).list_available(vendor_id=stall_id)
    return [MenuItemResponse.model_validate(item) for item in items]


@vendor_menu_router.post("", response_model=MenuItemResponse, status_code=status.HTTP_201_CREATED, summary="Create a menu item")
async def create_menu_item(payload: MenuItemCreate, vendor_id: VendorIdHeader, student: Student = Depends(get_current_student), session: AsyncSession = Depends(get_db_session)) -> MenuItemResponse:
    """Create an item for the authenticated owner's vendor stall."""
    return MenuItemResponse.model_validate(await MenuService(session).create_item(vendor_id, student, payload))


@vendor_menu_router.put("/{item_id}", response_model=MenuItemResponse, summary="Update a menu item")
async def update_menu_item(item_id: int, payload: MenuItemUpdate, vendor_id: VendorIdHeader, student: Student = Depends(get_current_student), session: AsyncSession = Depends(get_db_session)) -> MenuItemResponse:
    """Update one owned menu item, including price or preparation time."""
    return MenuItemResponse.model_validate(await MenuService(session).update_item(vendor_id, item_id, student, payload))


@vendor_menu_router.patch("/{item_id}/availability", response_model=MenuItemResponse, summary="Change item availability")
async def update_menu_availability(item_id: int, payload: MenuAvailabilityUpdate, vendor_id: VendorIdHeader, student: Student = Depends(get_current_student), session: AsyncSession = Depends(get_db_session)) -> MenuItemResponse:
    """Mark an owned menu item available or unavailable."""
    update = MenuItemUpdate(available=payload.available)
    return MenuItemResponse.model_validate(await MenuService(session).update_item(vendor_id, item_id, student, update))


@vendor_menu_router.delete("/{item_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete a menu item")
async def delete_menu_item(item_id: int, vendor_id: VendorIdHeader, student: Student = Depends(get_current_student), session: AsyncSession = Depends(get_db_session)) -> Response:
    """Delete an owned menu item that is not referenced by historical orders."""
    await MenuService(session).delete_item(vendor_id, item_id, student)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
