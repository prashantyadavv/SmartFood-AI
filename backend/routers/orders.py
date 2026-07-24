"""Authenticated student order endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends, Header, Response, status, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from backend.database.session import get_db_session
from backend.models.student import Student
from backend.models.vendor import Vendor
from backend.schemas.order import OrderCreate, OrderResponse, OrderUpdate
from backend.services.order_service import OrderService
from backend.utils.security import get_current_student

router = APIRouter(prefix="/orders", tags=["orders"])


@router.post("", response_model=OrderResponse, status_code=status.HTTP_201_CREATED, summary="Place a food order")
async def create_order(payload: OrderCreate, student: Student = Depends(get_current_student), session: AsyncSession = Depends(get_db_session)) -> OrderResponse:
    """Create an authenticated student's multi-item food order."""
    return OrderResponse.model_validate(await OrderService(session).create_order(student, payload))


@router.get("/history", response_model=list[OrderResponse], summary="List completed and cancelled orders")
async def order_history(student: Student = Depends(get_current_student), session: AsyncSession = Depends(get_db_session)) -> list[OrderResponse]:
    """Return historical orders for the currently authenticated student."""
    return [OrderResponse.model_validate(order) for order in await OrderService(session).list_orders(student.id, current=False)]


@router.get("/current", response_model=list[OrderResponse], summary="List active orders")
async def current_orders(student: Student = Depends(get_current_student), session: AsyncSession = Depends(get_db_session)) -> list[OrderResponse]:
    """Return active pending, confirmed, preparing, or ready orders."""
    return [OrderResponse.model_validate(order) for order in await OrderService(session).list_orders(student.id, current=True)]


@router.get("/vendor/current", response_model=list[OrderResponse], summary="List active orders for a vendor stall")
async def current_vendor_orders(
    vendor_id: Annotated[int, Header(alias="X-Vendor-ID", gt=0)],
    student: Student = Depends(get_current_student),
    session: AsyncSession = Depends(get_db_session),
) -> list[OrderResponse]:
    """Return active pending, confirmed, preparing, or ready orders for a specific stall."""
    vendor = await session.get(Vendor, vendor_id)
    if not vendor or vendor.owner_student_id != student.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You do not manage this vendor stall")
    return [OrderResponse.model_validate(order) for order in await OrderService(session).list_orders_for_vendor(vendor_id, current=True)]


@router.get("/vendor/history", response_model=list[OrderResponse], summary="List completed and cancelled orders for a vendor stall")
async def vendor_order_history(
    vendor_id: Annotated[int, Header(alias="X-Vendor-ID", gt=0)],
    student: Student = Depends(get_current_student),
    session: AsyncSession = Depends(get_db_session),
) -> list[OrderResponse]:
    """Return historical orders for a specific stall."""
    vendor = await session.get(Vendor, vendor_id)
    if not vendor or vendor.owner_student_id != student.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You do not manage this vendor stall")
    return [OrderResponse.model_validate(order) for order in await OrderService(session).list_orders_for_vendor(vendor_id, current=False)]


@router.get("/{order_id}", response_model=OrderResponse, summary="Get one order")
async def get_order(order_id: int, student: Student = Depends(get_current_student), session: AsyncSession = Depends(get_db_session)) -> OrderResponse:
    """Return one order owned by the authenticated student."""
    return OrderResponse.model_validate(await OrderService(session).get_order_for_student(order_id, student.id))


@router.put("/{order_id}", response_model=OrderResponse, summary="Update an order")
async def update_order(
    order_id: int,
    payload: OrderUpdate,
    vendor_id: Annotated[int | None, Header(alias="X-Vendor-ID", gt=0)] = None,
    student: Student = Depends(get_current_student),
    session: AsyncSession = Depends(get_db_session),
) -> OrderResponse:
    """Reschedule/cancel as a student, or advance status as the authenticated stall owner."""
    return OrderResponse.model_validate(
        await OrderService(session).update_order(order_id, student, payload, vendor_id)
    )


@router.delete("/{order_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Cancel an order")
async def delete_order(order_id: int, student: Student = Depends(get_current_student), session: AsyncSession = Depends(get_db_session)) -> Response:
    """Cancel an eligible order while retaining its audit history."""
    await OrderService(session).delete_order(order_id, student)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
