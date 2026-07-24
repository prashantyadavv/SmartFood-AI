"""Persistent WhatsApp conversation and message-history models."""

import enum
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, Enum, ForeignKey, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.database.base import Base
from backend.models.mixins import TimestampMixin


class ConversationState(str, enum.Enum):
    """Durable states in the WhatsApp ordering conversation."""

    IDLE = "idle"
    VIEWING_MENU = "viewing_menu"
    SELECTING_AREA = "selecting_area"
    SELECTING_SHOP = "selecting_shop"
    ORDERING = "ordering"
    SELECTING_PICKUP_TIME = "selecting_pickup_time"
    WAITING_FOR_PAYMENT = "waiting_for_payment"
    TRACKING_ORDER = "tracking_order"
    CONFIRMATION = "confirmation"


class MessageDirection(str, enum.Enum):
    """Direction of a WhatsApp message in the conversation history."""

    INBOUND = "inbound"
    OUTBOUND = "outbound"


class Conversation(TimestampMixin, Base):
    """One stateful WhatsApp conversation, keyed by the sender's phone number."""

    __tablename__ = "conversations"

    id: Mapped[int] = mapped_column(primary_key=True)
    phone_number: Mapped[str] = mapped_column(String(20), unique=True, index=True)
    display_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    state: Mapped[ConversationState] = mapped_column(
        Enum(ConversationState), default=ConversationState.IDLE, server_default=ConversationState.IDLE.value
    )
    context: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, server_default="{}")
    last_interaction_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)

    messages: Mapped[list["WhatsAppMessage"]] = relationship(
        back_populates="conversation", cascade="all, delete-orphan"
    )


class WhatsAppMessage(TimestampMixin, Base):
    """Auditable inbound/outbound WhatsApp message record."""

    __tablename__ = "whatsapp_messages"

    id: Mapped[int] = mapped_column(primary_key=True)
    conversation_id: Mapped[int] = mapped_column(ForeignKey("conversations.id", ondelete="CASCADE"), index=True)
    whatsapp_message_id: Mapped[str | None] = mapped_column(String(128), unique=True, nullable=True, index=True)
    direction: Mapped[MessageDirection] = mapped_column(Enum(MessageDirection), index=True)
    message_type: Mapped[str] = mapped_column(String(40))
    body: Mapped[str | None] = mapped_column(Text, nullable=True)
    raw_payload: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)

    conversation: Mapped["Conversation"] = relationship(back_populates="messages")
