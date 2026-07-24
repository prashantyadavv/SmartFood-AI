"""Simple, explainable demand forecasting based on completed order history."""

from collections import defaultdict
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.models.demand_prediction import DemandPrediction
from backend.models.menu_item import MenuItem
from backend.models.order import Order, OrderItem, OrderStatus
from backend.models.student import Student
from backend.models.vendor import Vendor

MODEL_VERSION = "moving-average-v1"


class PredictionService:
    """Create and retrieve forecasts only for vendor stalls owned by the caller."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create_forecast(
        self, vendor_id: int, student: Student, predicted_for: datetime, lookback_days: int
    ) -> list[tuple[DemandPrediction, str]]:
        vendor = await self._get_owned_vendor(vendor_id, student.id)
        target = predicted_for.astimezone(timezone.utc) if predicted_for.tzinfo else predicted_for.replace(tzinfo=timezone.utc)
        since = target - timedelta(days=lookback_days)
        items = list((await self._session.scalars(
            select(MenuItem).where(MenuItem.vendor_id == vendor.id).order_by(MenuItem.item_name)
        )).all())

        quantities = await self._historical_quantities(vendor.id, since, target)
        forecasts: list[tuple[DemandPrediction, str]] = []
        for item in items:
            # A calendar-day average is stable and intentionally understandable to stall operators.
            predicted_quantity = round(quantities[item.id] / lookback_days)
            expected_wait = round(item.preparation_time * max(predicted_quantity, 1) / 2, 1)
            prediction = DemandPrediction(
                menu_item_id=item.id,
                predicted_for=target,
                predicted_quantity=predicted_quantity,
                expected_wait_minutes=expected_wait,
                model_version=MODEL_VERSION,
            )
            self._session.add(prediction)
            forecasts.append((prediction, item.item_name))
        await self._session.commit()
        return forecasts

    async def list_forecasts(self, vendor_id: int, student: Student, from_time: datetime | None = None) -> list[tuple[DemandPrediction, str]]:
        await self._get_owned_vendor(vendor_id, student.id)
        statement = (
            select(DemandPrediction, MenuItem.item_name)
            .join(MenuItem, MenuItem.id == DemandPrediction.menu_item_id)
            .where(MenuItem.vendor_id == vendor_id)
            .order_by(DemandPrediction.predicted_for.desc(), MenuItem.item_name)
        )
        if from_time is not None:
            statement = statement.where(DemandPrediction.predicted_for >= from_time)
        return list((await self._session.execute(statement)).all())

    async def _get_owned_vendor(self, vendor_id: int, student_id: int) -> Vendor:
        vendor = await self._session.get(Vendor, vendor_id)
        if vendor is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Vendor stall not found")
        if vendor.owner_student_id != student_id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You do not manage this vendor stall")
        return vendor

    async def _historical_quantities(self, vendor_id: int, since: datetime, until: datetime) -> dict[int, int]:
        statement = (
            select(OrderItem.menu_item_id, func.coalesce(func.sum(OrderItem.quantity), 0))
            .join(Order, Order.id == OrderItem.order_id)
            .join(MenuItem, MenuItem.id == OrderItem.menu_item_id)
            .where(
                MenuItem.vendor_id == vendor_id,
                Order.status == OrderStatus.COMPLETED,
                Order.created_at >= since,
                Order.created_at < until,
            )
            .group_by(OrderItem.menu_item_id)
        )
        return defaultdict(int, {item_id: int(quantity) for item_id, quantity in (await self._session.execute(statement)).all()})
