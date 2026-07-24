"""Sales-report ORM model."""

from datetime import date
from decimal import Decimal

from sqlalchemy import Date, ForeignKey, Integer, Numeric, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from backend.database.base import Base
from backend.models.mixins import TimestampMixin


class SalesReport(TimestampMixin, Base):
    """Aggregated daily sales data for a vendor."""

    __tablename__ = "sales_reports"
    __table_args__ = (UniqueConstraint("vendor_id", "report_date", name="uq_sales_report_vendor_date"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    vendor_id: Mapped[int] = mapped_column(ForeignKey("vendors.id", ondelete="CASCADE"), index=True)
    report_date: Mapped[date] = mapped_column(Date, index=True)
    orders_completed: Mapped[int] = mapped_column(Integer, default=0)
    revenue: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"))
