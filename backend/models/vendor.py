"""Vendor ORM model."""

from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.database.base import Base
from backend.models.mixins import TimestampMixin

if TYPE_CHECKING:
    from backend.models.menu_item import MenuItem
    from backend.models.student import Student


class Vendor(TimestampMixin, Base):
    """Food-stall operator responsible for menu items and fulfillment."""

    __tablename__ = "vendors"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    stall_name: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    area: Mapped[str] = mapped_column(String(120), default="Other", server_default="Other", index=True)
    block: Mapped[str | None] = mapped_column(String(120), nullable=True)
    phone: Mapped[str] = mapped_column(String(20), unique=True, index=True)
    owner_student_id: Mapped[int | None] = mapped_column(
        ForeignKey("students.id", ondelete="SET NULL"), nullable=True, index=True
    )

    owner: Mapped["Student | None"] = relationship(back_populates="vendors")
    menu_items: Mapped[list["MenuItem"]] = relationship(back_populates="vendor")
