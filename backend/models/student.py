"""Student ORM model."""

from typing import TYPE_CHECKING

from sqlalchemy import Boolean, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.database.base import Base
from backend.models.mixins import TimestampMixin

if TYPE_CHECKING:
    from backend.models.order import Order
    from backend.models.vendor import Vendor


class Student(TimestampMixin, Base):
    """A student eligible to authenticate and place food orders."""

    __tablename__ = "students"

    id: Mapped[int] = mapped_column(primary_key=True)
    registration_number: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(120))
    phone: Mapped[str] = mapped_column(String(20), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")

    orders: Mapped[list["Order"]] = relationship(back_populates="student")
    vendors: Mapped[list["Vendor"]] = relationship(back_populates="owner")
