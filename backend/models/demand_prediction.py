"""Demand-prediction ORM model."""

from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from backend.database.base import Base
from backend.models.mixins import TimestampMixin


class DemandPrediction(TimestampMixin, Base):
    """A model-generated estimate of item demand for a future time window."""

    __tablename__ = "demand_predictions"

    id: Mapped[int] = mapped_column(primary_key=True)
    menu_item_id: Mapped[int] = mapped_column(ForeignKey("menu_items.id", ondelete="CASCADE"), index=True)
    predicted_for: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    predicted_quantity: Mapped[int] = mapped_column(Integer)
    expected_wait_minutes: Mapped[float] = mapped_column(Float)
    model_version: Mapped[str] = mapped_column(String(80))
