"""Shared SQLAlchemy declarative base and model imports for metadata discovery."""

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy ORM models."""


# Import models so Alembic discovers every table through Base.metadata.
from backend.models.demand_prediction import DemandPrediction  # noqa: E402, F401
from backend.models.conversation import Conversation, WhatsAppMessage  # noqa: E402, F401
from backend.models.menu_item import MenuItem  # noqa: E402, F401
from backend.models.order import Order, OrderItem  # noqa: E402, F401
from backend.models.sales_report import SalesReport  # noqa: E402, F401
from backend.models.student import Student  # noqa: E402, F401
from backend.models.vendor import Vendor  # noqa: E402, F401
