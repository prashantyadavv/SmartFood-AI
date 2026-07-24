"""Menu request and response schemas."""

from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class MenuItemCreate(BaseModel):
    """Payload for adding a menu item to an owned vendor stall."""

    stall_name: str = Field(min_length=2, max_length=120, examples=["Central Canteen"])
    item_name: str = Field(min_length=2, max_length=120, examples=["Veg Burger"])
    category: str = Field(default="Other", min_length=2, max_length=80, examples=["Snacks"])
    price: Decimal = Field(gt=0, max_digits=10, decimal_places=2, examples=[60.00])
    preparation_time: int = Field(gt=0, le=180, examples=[8], description="Minutes")
    available: bool = True

    @field_validator("stall_name", "item_name", "category")
    @classmethod
    def normalize_text(cls, value: str) -> str:
        """Trim labels used for display and filtering."""
        value = value.strip()
        if not value:
            raise ValueError("Value cannot be blank")
        return value


class MenuItemUpdate(BaseModel):
    """Mutable menu-item fields for a vendor."""

    stall_name: str | None = Field(default=None, min_length=2, max_length=120)
    item_name: str | None = Field(default=None, min_length=2, max_length=120)
    category: str | None = Field(default=None, min_length=2, max_length=80)
    price: Decimal | None = Field(default=None, gt=0, max_digits=10, decimal_places=2)
    preparation_time: int | None = Field(default=None, gt=0, le=180)
    available: bool | None = None

    @field_validator("stall_name", "item_name", "category")
    @classmethod
    def normalize_optional_text(cls, value: str | None) -> str | None:
        """Trim optional labels when supplied."""
        if value is None:
            return value
        value = value.strip()
        if not value:
            raise ValueError("Value cannot be blank")
        return value


class MenuAvailabilityUpdate(BaseModel):
    """Availability-only update payload."""

    available: bool = Field(examples=[False])


class MenuItemResponse(BaseModel):
    """Public menu-item representation."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    vendor_id: int
    stall_name: str
    item_name: str
    category: str
    price: Decimal
    preparation_time: int
    available: bool
