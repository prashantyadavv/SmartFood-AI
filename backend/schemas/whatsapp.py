"""Schemas for Meta WhatsApp Cloud API webhooks and messages."""

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class WhatsAppProfile(BaseModel):
    """Sender profile supplied by Meta when available."""

    model_config = ConfigDict(extra="ignore")

    name: str | None = None


class WhatsAppContact(BaseModel):
    """Sender contact record embedded in a webhook change."""

    model_config = ConfigDict(extra="ignore")

    wa_id: str
    profile: WhatsAppProfile | None = None


class WhatsAppText(BaseModel):
    """Body for a text message."""

    model_config = ConfigDict(extra="ignore")

    body: str


class WhatsAppInteractiveReply(BaseModel):
    """Reply-button or list-row selection."""

    model_config = ConfigDict(extra="ignore")

    id: str
    title: str | None = None


class WhatsAppInteractive(BaseModel):
    """Interactive selection payload from Meta."""

    model_config = ConfigDict(extra="ignore")

    type: str
    button_reply: WhatsAppInteractiveReply | None = None
    list_reply: WhatsAppInteractiveReply | None = None


class WhatsAppIncomingMessage(BaseModel):
    """Supported inbound message fields from a WhatsApp webhook."""

    model_config = ConfigDict(extra="ignore")

    id: str
    from_: str = Field(alias="from")
    timestamp: str
    type: str
    text: WhatsAppText | None = None
    interactive: WhatsAppInteractive | None = None

    def body(self) -> str | None:
        """Extract a normalized body from text or interactive replies."""
        if self.type == "text" and self.text:
            return self.text.body
        if self.type == "interactive" and self.interactive:
            reply = self.interactive.button_reply or self.interactive.list_reply
            return reply.id if reply else None
        return None


class WhatsAppValue(BaseModel):
    """Value object inside a WhatsApp messages webhook change."""

    model_config = ConfigDict(extra="ignore")

    messaging_product: str | None = None
    contacts: list[WhatsAppContact] = Field(default_factory=list)
    messages: list[WhatsAppIncomingMessage] = Field(default_factory=list)


class WhatsAppChange(BaseModel):
    """A change notification from the WhatsApp business account."""

    model_config = ConfigDict(extra="ignore")

    field: str
    value: WhatsAppValue


class WhatsAppEntry(BaseModel):
    """A Meta webhook entry containing one or more changes."""

    model_config = ConfigDict(extra="ignore")

    id: str
    changes: list[WhatsAppChange]


class WhatsAppWebhookPayload(BaseModel):
    """Validated top-level Meta WhatsApp Cloud API webhook payload."""

    model_config = ConfigDict(extra="ignore")

    object: str
    entry: list[WhatsAppEntry]


class IncomingWhatsAppMessage(BaseModel):
    """Application-friendly representation of one supported inbound event."""

    message_id: str
    phone_number: str
    sender_name: str | None
    timestamp: str
    message_type: str
    body: str
    raw_payload: dict[str, Any]
