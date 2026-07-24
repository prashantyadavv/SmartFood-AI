"""Order request and response schemas."""

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from backend.models.order import OrderStatus
from backend.schemas.menu import MenuItemResponse


class OrderItemCreate(BaseModel):
    """One requested menu item and its positive quantity."""

    menu_item_id: int = Field(gt=0, examples=[1])
    quantity: int = Field(gt=0, le=20, examples=[2])


class OrderCreate(BaseModel):
    """Payload for placing an order with one or more menu items."""

    items: list[OrderItemCreate] = Field(min_length=1, examples=[[{"menu_item_id": 1, "quantity": 2}]])
    pickup_time: datetime = Field(examples=["2026-07-20T13:00:00+05:30"])
    special_instructions: str | None = Field(default=None, max_length=500, examples=["No onions, please"])

    @field_validator("pickup_time")
    @classmethod
    def validate_pickup_time(cls, value: datetime) -> datetime:
        """Reject past and timezone-naive pickup times."""
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Pickup time must include a timezone offset")
        if value <= datetime.now(value.tzinfo):
            raise ValueError("Pickup time cannot be in the past")
        return value

    @model_validator(mode="after")
    def reject_duplicate_items(self) -> "OrderCreate":
        """Require quantities for a menu item to be represented once."""
        item_ids = [item.menu_item_id for item in self.items]
        if len(item_ids) != len(set(item_ids)):
            raise ValueError("Each menu item may appear only once per order")
        return self


class OrderUpdate(BaseModel):
    """Allowed student or authorized vendor updates to an existing order."""

    pickup_time: datetime | None = Field(default=None, examples=["2026-07-20T13:30:00+05:30"])
    cancel: bool = Field(default=False, examples=[True])
    status: OrderStatus | None = Field(default=None, examples=["confirmed"])

    @field_validator("pickup_time")
    @classmethod
    def validate_new_pickup_time(cls, value: datetime | None) -> datetime | None:
        """Reject past or timezone-naive replacement pickup times."""
        if value is None:
            return value
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Pickup time must include a timezone offset")
        if value <= datetime.now(value.tzinfo):
            raise ValueError("Pickup time cannot be in the past")
        return value

    @model_validator(mode="after")
    def require_change(self) -> "OrderUpdate":
        """Reject empty update requests."""
        if self.pickup_time is None and not self.cancel and self.status is None:
            raise ValueError("Provide pickup_time, cancel=true, or status")
        if self.cancel and self.status is not None:
            raise ValueError("Cancellation cannot be combined with a status change")
        return self


class OrderItemResponse(BaseModel):
    """A priced line item in an order."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    menu_item_id: int
    quantity: int
    unit_price: Decimal
    subtotal: Decimal
    menu_item: MenuItemResponse


class OrderResponse(BaseModel):
    """Order representation for students and approved vendor operators."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    order_number: str
    status: OrderStatus
    pickup_time: datetime
    total_price: Decimal
    estimated_preparation_minutes: int
    special_instructions: str | None
    items: list[OrderItemResponse]
