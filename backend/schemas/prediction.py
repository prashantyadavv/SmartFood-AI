"""Schemas for vendor demand forecasts."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class DemandPredictionResponse(BaseModel):
    """A persisted estimate for one menu item and pickup window."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    menu_item_id: int
    item_name: str
    predicted_for: datetime
    predicted_quantity: int = Field(ge=0)
    expected_wait_minutes: float = Field(ge=0)
    model_version: str


class DemandForecastRequest(BaseModel):
    """Request a fresh forecast for a vendor-owned stall."""

    predicted_for: datetime
    lookback_days: int = Field(default=28, ge=7, le=180)
