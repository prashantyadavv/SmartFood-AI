"""Order lifecycle and pricing business operations."""

import logging
from decimal import Decimal

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from backend.models.menu_item import MenuItem
from backend.models.order import Order, OrderItem, OrderStatus
from backend.models.student import Student
from backend.models.vendor import Vendor
from backend.schemas.order import OrderCreate, OrderUpdate

logger = logging.getLogger(__name__)

ORDER_LOAD_OPTIONS = (selectinload(Order.items).selectinload(OrderItem.menu_item),)
VENDOR_TRANSITIONS: dict[OrderStatus, set[OrderStatus]] = {
    OrderStatus.PENDING: {OrderStatus.CONFIRMED},
    OrderStatus.CONFIRMED: {OrderStatus.PREPARING},
    OrderStatus.PREPARING: {OrderStatus.READY},
    OrderStatus.READY: {OrderStatus.COMPLETED},
}
CANCELLABLE_STATUSES = {OrderStatus.PENDING, OrderStatus.CONFIRMED}


class OrderService:
    """Encapsulate atomic order placement, reads, and safe state changes."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create_order(self, student: Student, payload: OrderCreate) -> Order:
        """Price and persist an order only when every requested item is available."""
        item_ids = [line.menu_item_id for line in payload.items]
        menu_items = list(
            (await self._session.scalars(select(MenuItem).where(MenuItem.id.in_(item_ids)))).all()
        )
        items_by_id = {item.id: item for item in menu_items}
        missing_ids = sorted(set(item_ids) - set(items_by_id))
        if missing_ids:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Menu item(s) not found: {missing_ids}",
            )
        unavailable_ids = sorted(item.id for item in menu_items if not item.available)
        if unavailable_ids:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Menu item(s) unavailable: {unavailable_ids}",
            )

        total = Decimal("0.00")
        preparation_minutes = 0
        order_lines: list[OrderItem] = []
        for request_line in payload.items:
            menu_item = items_by_id[request_line.menu_item_id]
            subtotal = menu_item.price * request_line.quantity
            total += subtotal
            preparation_minutes += menu_item.preparation_time * request_line.quantity
            order_lines.append(
                OrderItem(
                    menu_item_id=menu_item.id,
                    quantity=request_line.quantity,
                    unit_price=menu_item.price,
                    subtotal=subtotal,
                )
            )

        order = Order(
            student_id=student.id,
            order_number="PENDING",
            pickup_time=payload.pickup_time,
            total_price=total,
            estimated_preparation_minutes=preparation_minutes,
            special_instructions=payload.special_instructions,
            items=order_lines,
        )
        try:
            self._session.add(order)
            await self._session.flush()
            order.order_number = f"LPU{order.created_at.year if order.created_at else payload.pickup_time.year}{order.id:05d}"
            await self._session.commit()
        except Exception:
            await self._session.rollback()
            raise

        created = await self.get_order_for_student(order.id, student.id)
        logger.info("Order created", extra={"order_id": created.id, "student_id": student.id})
        return created

    async def get_order_for_student(self, order_id: int, student_id: int) -> Order:
        """Return an order belonging to a student with all item data preloaded."""
        statement = (
            select(Order)
            .where(Order.id == order_id, Order.student_id == student_id)
            .options(*ORDER_LOAD_OPTIONS)
        )
        order = await self._session.scalar(statement)
        if order is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found")
        return order

    async def list_orders(self, student_id: int, *, current: bool) -> list[Order]:
        """Return either active orders or completed/cancelled student history."""
        statement = select(Order).where(Order.student_id == student_id).options(*ORDER_LOAD_OPTIONS)
        if current:
            statement = statement.where(Order.status.notin_([OrderStatus.COMPLETED, OrderStatus.CANCELLED]))
        else:
            statement = statement.where(Order.status.in_([OrderStatus.COMPLETED, OrderStatus.CANCELLED]))
        statement = statement.order_by(Order.pickup_time.desc())
        return list((await self._session.scalars(statement)).unique().all())

    async def list_orders_for_vendor(self, vendor_id: int, *, current: bool) -> list[Order]:
        """Return either active orders or completed/cancelled history for a specific vendor."""
        statement = (
            select(Order)
            .join(OrderItem, Order.id == OrderItem.order_id)
            .join(MenuItem, OrderItem.menu_item_id == MenuItem.id)
            .where(MenuItem.vendor_id == vendor_id)
            .options(*ORDER_LOAD_OPTIONS)
        )
        if current:
            statement = statement.where(Order.status.notin_([OrderStatus.COMPLETED, OrderStatus.CANCELLED]))
        else:
            statement = statement.where(Order.status.in_([OrderStatus.COMPLETED, OrderStatus.CANCELLED]))
        statement = statement.order_by(Order.pickup_time.desc())
        return list((await self._session.scalars(statement)).unique().all())

    async def update_order(
        self, order_id: int, student: Student, payload: OrderUpdate, vendor_id: int | None = None
    ) -> Order:
        """Allow students to update their orders and owners to progress stall fulfillment."""
        if vendor_id is not None:
            return await self._update_order_as_vendor(order_id, vendor_id, student, payload)
        order = await self.get_order_for_student(order_id, student.id)
        if payload.cancel:
            if order.status not in CANCELLABLE_STATUSES:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Orders can only be cancelled while pending or confirmed",
                )
            order.status = OrderStatus.CANCELLED
            logger.info("Order cancelled", extra={"order_id": order.id, "student_id": student.id})
        elif payload.pickup_time is not None:
            if order.status not in CANCELLABLE_STATUSES:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Pickup time can only be changed while pending or confirmed",
                )
            order.pickup_time = payload.pickup_time
            logger.info("Order pickup updated", extra={"order_id": order.id, "student_id": student.id})
        elif payload.status is not None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Students cannot change order fulfillment status",
            )
        await self._session.commit()
        refreshed = await self.get_order_for_student(order.id, student.id)
        return refreshed

    async def _update_order_as_vendor(
        self, order_id: int, vendor_id: int, student: Student, payload: OrderUpdate
    ) -> Order:
        """Progress an order only when the caller owns the stall for every line item."""
        vendor = await self._session.get(Vendor, vendor_id)
        if vendor is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Vendor stall not found")
        if vendor.owner_student_id != student.id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You do not manage this vendor stall")
        order = await self._session.scalar(select(Order).where(Order.id == order_id).options(*ORDER_LOAD_OPTIONS))
        if order is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found")
        if any(line.menu_item.vendor_id != vendor_id for line in order.items):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Vendor status updates require every order item to belong to this stall",
            )
        if payload.status is None or payload.cancel or payload.pickup_time is not None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Vendors may update only the fulfillment status",
            )
        allowed_statuses = VENDOR_TRANSITIONS.get(order.status, set())
        if payload.status not in allowed_statuses:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Invalid status transition from {order.status.value} to {payload.status.value}",
            )
        order.status = payload.status
        await self._session.commit()
        logger.info(
            "Order fulfillment status updated",
            extra={"order_id": order.id, "vendor_id": vendor_id, "status": order.status.value},
        )
        return order

    async def delete_order(self, order_id: int, student: Student) -> None:
        """Cancel an eligible order; retain it as an auditable cancelled record."""
        order = await self.get_order_for_student(order_id, student.id)
        if order.status not in CANCELLABLE_STATUSES:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Orders can only be cancelled while pending or confirmed",
            )
        order.status = OrderStatus.CANCELLED
        await self._session.commit()
        logger.info("Order cancelled through delete endpoint", extra={"order_id": order.id, "student_id": student.id})
