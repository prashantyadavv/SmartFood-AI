"""Menu query and vendor-management business operations."""

from decimal import Decimal

from fastapi import HTTPException, status
from sqlalchemy import Select, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from backend.models.menu_item import MenuItem
from backend.models.student import Student
from backend.models.vendor import Vendor
from backend.schemas.menu import MenuItemCreate, MenuItemUpdate


class MenuService:
    """Encapsulate menu reads and authorized menu mutations."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def list_available(
        self,
        *,
        search: str | None = None,
        category: str | None = None,
        min_price: Decimal | None = None,
        max_price: Decimal | None = None,
        vendor_id: int | None = None,
    ) -> list[MenuItem]:
        """Return available menu items subject to optional public filters."""
        statement: Select[tuple[MenuItem]] = select(MenuItem).where(MenuItem.available.is_(True))
        if vendor_id is not None:
            statement = statement.where(MenuItem.vendor_id == vendor_id)
        if search:
            statement = statement.where(MenuItem.item_name.ilike(f"%{search.strip()}%"))
        if category:
            statement = statement.where(MenuItem.category.ilike(category.strip()))
        if min_price is not None:
            statement = statement.where(MenuItem.price >= min_price)
        if max_price is not None:
            statement = statement.where(MenuItem.price <= max_price)
        statement = statement.order_by(MenuItem.stall_name, MenuItem.category, MenuItem.item_name)
        return list((await self._session.scalars(statement)).all())

    async def get_available_item(self, item_id: int) -> MenuItem:
        """Return one public menu item or a 404 response."""
        item = await self._session.scalar(
            select(MenuItem).where(MenuItem.id == item_id, MenuItem.available.is_(True))
        )
        if item is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Available menu item not found")
        return item

    async def _get_owned_vendor(self, vendor_id: int, student: Student) -> Vendor:
        vendor = await self._session.get(Vendor, vendor_id)
        if vendor is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Vendor stall not found")
        if vendor.owner_student_id != student.id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You do not manage this vendor stall")
        return vendor

    async def create_item(self, vendor_id: int, student: Student, payload: MenuItemCreate) -> MenuItem:
        """Create a menu item after verifying authenticated stall ownership."""
        await self._get_owned_vendor(vendor_id, student)
        item = MenuItem(vendor_id=vendor_id, **payload.model_dump())
        self._session.add(item)
        await self._session.commit()
        await self._session.refresh(item)
        return item

    async def update_item(
        self, vendor_id: int, item_id: int, student: Student, payload: MenuItemUpdate
    ) -> MenuItem:
        """Update permitted item fields after verifying vendor ownership."""
        await self._get_owned_vendor(vendor_id, student)
        item = await self._session.scalar(select(MenuItem).where(MenuItem.id == item_id, MenuItem.vendor_id == vendor_id))
        if item is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Menu item not found")
        for field, value in payload.model_dump(exclude_unset=True).items():
            setattr(item, field, value)
        await self._session.commit()
        await self._session.refresh(item)
        return item

    async def delete_item(self, vendor_id: int, item_id: int, student: Student) -> None:
        """Remove an unreferenced menu item owned by the current vendor operator."""
        await self._get_owned_vendor(vendor_id, student)
        item = await self._session.scalar(select(MenuItem).where(MenuItem.id == item_id, MenuItem.vendor_id == vendor_id))
        if item is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Menu item not found")
        await self._session.delete(item)
        try:
            await self._session.commit()
        except IntegrityError as exception:
            await self._session.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Menu items referenced by orders cannot be deleted; mark them unavailable instead",
            ) from exception
