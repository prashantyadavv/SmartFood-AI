"""Menu item ORM model."""

from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, ForeignKey, Integer, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.database.base import Base
from backend.models.mixins import TimestampMixin

if TYPE_CHECKING:
    from backend.models.order import OrderItem
    from backend.models.vendor import Vendor


class MenuItem(TimestampMixin, Base):
    """An orderable food or beverage item for a vendor stall."""

    __tablename__ = "menu_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    vendor_id: Mapped[int] = mapped_column(ForeignKey("vendors.id", ondelete="CASCADE"), index=True)
    stall_name: Mapped[str] = mapped_column(String(120), index=True)
    item_name: Mapped[str] = mapped_column(String(120), index=True)
    category: Mapped[str] = mapped_column(String(80), default="Other", server_default="Other", index=True)
    price: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    preparation_time: Mapped[int] = mapped_column(Integer, comment="Preparation time in minutes")
    available: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1", index=True)

    vendor: Mapped["Vendor"] = relationship(back_populates="menu_items")
    order_items: Mapped[list["OrderItem"]] = relationship(back_populates="menu_item")
