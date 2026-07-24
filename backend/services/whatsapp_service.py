"""Meta WhatsApp Cloud API client and persistent conversation orchestration."""

import asyncio
import logging
from datetime import datetime, timezone
from typing import Any

import httpx
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from backend.config.settings import get_settings
from backend.models.conversation import Conversation, ConversationState, MessageDirection, WhatsAppMessage
from backend.models.menu_item import MenuItem
from backend.models.vendor import Vendor
from backend.schemas.whatsapp import IncomingWhatsAppMessage, WhatsAppWebhookPayload

logger = logging.getLogger(__name__)
TRANSIENT_STATUS_CODES = {408, 429, 500, 502, 503, 504}


class WhatsAppAPIError(Exception):
    """A failure returned by or encountered while reaching Meta's API."""


class WhatsAppService:
    """Resilient async client for sending messages through WhatsApp Cloud API."""

    def __init__(self) -> None:
        self._settings = get_settings()

    @property
    def _messages_url(self) -> str:
        return (
            f"https://graph.facebook.com/{self._settings.whatsapp_api_version}/"
            f"{self._settings.whatsapp_phone_number_id}/messages"
        )

    async def _send(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Send a payload, retrying only transient network and API failures."""
        if not self._settings.whatsapp_access_token or not self._settings.whatsapp_phone_number_id:
            raise WhatsAppAPIError("WhatsApp Cloud API credentials are not configured")
        headers = {
            "Authorization": f"Bearer {self._settings.whatsapp_access_token}",
            "Content-Type": "application/json",
        }
        logger.info(
            "Token starts with: %s",
            self._settings.whatsapp_access_token[:15]
        )

        logger.info(
            "Phone Number ID: %s",
            self._settings.whatsapp_phone_number_id
        )
        last_error: Exception | None = None
        async with httpx.AsyncClient(timeout=self._settings.whatsapp_request_timeout_seconds) as client:
            for attempt in range(self._settings.whatsapp_max_retries + 1):
                try:
                    response = await client.post(self._messages_url, headers=headers, json=payload)
                    if response.status_code not in TRANSIENT_STATUS_CODES:
                        if response.is_error:
                            logger.error("WhatsApp API request failed: %s", response.text)
                            with open("meta_api_error.log", "a") as f:
                                f.write(f"API Error {response.status_code}: {response.text}\n")
                            raise WhatsAppAPIError(f"WhatsApp API returned HTTP {response.status_code}")
                        return response.json()
                    last_error = WhatsAppAPIError(f"WhatsApp API returned transient HTTP {response.status_code}")
                except (httpx.TimeoutException, httpx.TransportError) as exception:
                    last_error = exception
                if attempt < self._settings.whatsapp_max_retries:
                    await asyncio.sleep(2**attempt)
        raise WhatsAppAPIError("WhatsApp API request failed after retries") from last_error

    async def send_text_message(self, recipient: str, body: str) -> dict[str, Any]:
        """Send a plain text message to a WhatsApp recipient."""
        return await self._send({"messaging_product": "whatsapp", "to": recipient, "type": "text", "text": {"body": body}})

    async def send_template_message(
        self, recipient: str, template_name: str, language_code: str = "en_US", components: list[dict[str, Any]] | None = None
    ) -> dict[str, Any]:
        """Send an approved WhatsApp template message."""
        template: dict[str, Any] = {"name": template_name, "language": {"code": language_code}}
        if components:
            template["components"] = components
        return await self._send({"messaging_product": "whatsapp", "to": recipient, "type": "template", "template": template})

    async def send_interactive_buttons(self, recipient: str, body: str, buttons: list[tuple[str, str]]) -> dict[str, Any]:
        """Send up to three reply buttons with stable application IDs."""
        if not 1 <= len(buttons) <= 3:
            raise ValueError("WhatsApp reply buttons require between 1 and 3 options")
        return await self._send({
            "messaging_product": "whatsapp", "to": recipient, "type": "interactive",
            "interactive": {"type": "button", "body": {"text": body}, "action": {"buttons": [
                {"type": "reply", "reply": {"id": button_id, "title": title[:20]}} for button_id, title in buttons
            ]}},
        })

    async def send_list_message(self, recipient: str, body: str, button_label: str, sections: list[dict[str, Any]]) -> dict[str, Any]:
        """Send a WhatsApp list message containing selectable menu rows."""
        return await self._send({
            "messaging_product": "whatsapp", "to": recipient, "type": "interactive",
            "interactive": {"type": "list", "body": {"text": body}, "action": {"button": button_label[:20], "sections": sections}},
        })

    async def mark_message_as_read(self, message_id: str) -> dict[str, Any]:
        """Mark a received WhatsApp message as read."""
        return await self._send({"messaging_product": "whatsapp", "status": "read", "message_id": message_id})


class WhatsAppConversationService:
    """Persist inbound/outbound history and execute the basic chatbot state machine."""

    def __init__(self, session: AsyncSession, client: WhatsAppService | None = None) -> None:
        self._session = session
        self._client = client or WhatsAppService()

    @staticmethod
    def extract_messages(payload: WhatsAppWebhookPayload) -> list[IncomingWhatsAppMessage]:
        """Extract supported text/interactive messages and ignore all other events."""
        extracted: list[IncomingWhatsAppMessage] = []
        for entry in payload.entry:
            for change in entry.changes:
                if change.field != "messages" or change.value.messaging_product != "whatsapp":
                    continue
                names = {contact.wa_id: contact.profile.name if contact.profile else None for contact in change.value.contacts}
                for message in change.value.messages:
                    body = message.body()
                    if body is None:
                        logger.info("Ignoring unsupported WhatsApp message type: %s", message.type)
                        continue
                    extracted.append(IncomingWhatsAppMessage(
                        message_id=message.id, phone_number=message.from_, sender_name=names.get(message.from_),
                        timestamp=message.timestamp, message_type=message.type, body=body.strip(),
                        raw_payload=message.model_dump(by_alias=True),
                    ))
        return extracted

    async def process_incoming(self, incoming: IncomingWhatsAppMessage) -> None:
        """Deduplicate, persist, acknowledge, and respond to one incoming message."""
        duplicate = await self._session.scalar(
            select(WhatsAppMessage.id).where(WhatsAppMessage.whatsapp_message_id == incoming.message_id)
        )
        if duplicate is not None:
            logger.info("Ignoring duplicate WhatsApp webhook delivery", extra={"message_id": incoming.message_id})
            return
        conversation = await self._session.scalar(
            select(Conversation).where(Conversation.phone_number == incoming.phone_number)
        )
        if conversation is None:
            conversation = Conversation(
                phone_number=incoming.phone_number,
                display_name=incoming.sender_name,
                state=ConversationState.IDLE,
                last_interaction_at=datetime.now(timezone.utc),
            )
            self._session.add(conversation)
            await self._session.flush()
        else:
            conversation.display_name = incoming.sender_name or conversation.display_name
            conversation.last_interaction_at = datetime.now(timezone.utc)
        self._session.add(WhatsAppMessage(
            conversation_id=conversation.id, whatsapp_message_id=incoming.message_id,
            direction=MessageDirection.INBOUND, message_type=incoming.message_type,
            body=incoming.body, raw_payload=incoming.raw_payload,
        ))
        try:
            await self._session.commit()
        except IntegrityError:
            await self._session.rollback()
            logger.info("Ignoring concurrent duplicate WhatsApp delivery", extra={"message_id": incoming.message_id})
            return

        logger.info("Incoming WhatsApp message", extra={"phone": incoming.phone_number, "message_id": incoming.message_id})
        try:
            await self._client.mark_message_as_read(incoming.message_id)
        except WhatsAppAPIError:
            logger.warning("Unable to mark WhatsApp message as read", exc_info=True)
        await self._advance_state(conversation, incoming.body)

    async def _record_outgoing(self, conversation: Conversation, message_type: str, body: str, response: dict[str, Any]) -> None:
        message_id = next(iter(response.get("messages", [])), {}).get("id")
        self._session.add(WhatsAppMessage(
            conversation_id=conversation.id, whatsapp_message_id=message_id,
            direction=MessageDirection.OUTBOUND, message_type=message_type, body=body, raw_payload=response,
        ))
        await self._session.commit()
        logger.info("Outgoing WhatsApp message", extra={"conversation_id": conversation.id, "message_id": message_id})

    async def _send_text(self, conversation: Conversation, body: str) -> None:
        response = await self._client.send_text_message(conversation.phone_number, body)
        await self._record_outgoing(conversation, "text", body, response)

    async def _send_welcome(self, conversation: Conversation) -> None:
        body = "Welcome to SmartFood AI 👋\n\nChoose an option:"
        response = await self._client.send_interactive_buttons(conversation.phone_number, body, [
            ("menu", "View Menu"), ("order", "Order Food"), ("track", "Track Order"),
        ])
        await self._record_outgoing(conversation, "interactive_button", body, response)
        await self._send_text(conversation, "Reply *help* anytime for assistance.")

    async def _show_menu(self, conversation: Conversation) -> None:
        """Start the menu flow: area, then shop, then item."""
        areas = list((await self._session.scalars(
            select(Vendor.area).join(MenuItem).where(MenuItem.available.is_(True)).distinct().order_by(Vendor.area)
        )).all())
        if not areas:
            await self._send_text(conversation, "No menu items are available right now. Please try again shortly.")
            return
        conversation.context = {}
        conversation.state = ConversationState.SELECTING_AREA
        await self._session.commit()
        rows = [{"id": f"area:{area}", "title": area[:24]} for area in areas]
        response = await self._client.send_list_message(
            conversation.phone_number, "First, select your area.", "Select area", [{"title": "Available areas", "rows": rows}]
        )
        await self._record_outgoing(conversation, "interactive_list", "Select area", response)
        return
        rows = [{"id": f"menu:{item.id}", "title": item.item_name[:24], "description": f"₹{item.price} · {item.stall_name}"[:72]} for item in items]
        response = await self._client.send_list_message(conversation.phone_number, "Choose an available item to begin your order.", "View menu", [{"title": "Available food", "rows": rows}])
        await self._record_outgoing(conversation, "interactive_list", "Available menu", response)

    async def _show_shops(self, conversation: Conversation, page: int = 0) -> None:
        context = dict(conversation.context or {})
        area = context.get("selected_area")
        if not area:
            await self._show_menu(conversation)
            return
        shops = list((await self._session.scalars(
            select(Vendor).join(MenuItem).where(Vendor.area == area, MenuItem.available.is_(True)).distinct().order_by(Vendor.stall_name)
        )).all())
        start = page * 9
        choices = shops[start:start + 9]
        if not choices:
            await self._show_shops(conversation, 0)
            return
        context["shop_page"] = page
        conversation.context = context
        conversation.state = ConversationState.SELECTING_SHOP
        await self._session.commit()
        rows = [{"id": f"shop:{shop.id}", "title": shop.stall_name[:24], "description": (shop.block or area)[:72]} for shop in choices]
        if start + 9 < len(shops):
            rows.append({"id": f"shops:{page + 1}", "title": "More shops"})
        response = await self._client.send_list_message(
            conversation.phone_number, f"Area: {area}. Now select a shop.", "Select shop", [{"title": "Shops", "rows": rows}]
        )
        await self._record_outgoing(conversation, "interactive_list", "Select shop", response)

    async def _show_items(self, conversation: Conversation, page: int = 0) -> None:
        context = dict(conversation.context or {})
        vendor_id = context.get("selected_vendor_id")
        if not vendor_id:
            await self._show_shops(conversation)
            return
        items = list((await self._session.scalars(
            select(MenuItem).where(MenuItem.vendor_id == vendor_id, MenuItem.available.is_(True)).order_by(MenuItem.category, MenuItem.item_name)
        )).all())
        start = page * 9
        choices = items[start:start + 9]
        if not choices:
            await self._show_shops(conversation)
            return
        context["item_page"] = page
        conversation.context = context
        conversation.state = ConversationState.VIEWING_MENU
        await self._session.commit()
        rows = [{"id": f"menu:{item.id}", "title": item.item_name[:24], "description": f"INR {item.price} - {item.category}"[:72]} for item in choices]
        if start + 9 < len(items):
            rows.append({"id": f"items:{page + 1}", "title": "More items"})
        response = await self._client.send_list_message(
            conversation.phone_number, f"Shop: {context.get('selected_shop_name', 'selected shop')}. Finally, select an item.", "Select item", [{"title": "Menu items", "rows": rows}]
        )
        await self._record_outgoing(conversation, "interactive_list", "Select item", response)

    async def _choose_area(self, conversation: Conversation, command: str) -> None:
        area = command.removeprefix("area:")
        exists = await self._session.scalar(select(Vendor.id).where(Vendor.area == area).limit(1))
        if exists is None:
            await self._send_text(conversation, "That area is unavailable. Reply *1* to select an area again.")
            return
        conversation.context = {"selected_area": area}
        await self._show_shops(conversation)

    async def _choose_shop(self, conversation: Conversation, command: str) -> None:
        try:
            vendor_id = int(command.removeprefix("shop:"))
        except ValueError:
            await self._send_text(conversation, "That shop selection is invalid. Reply *1* to start again.")
            return
        area = (conversation.context or {}).get("selected_area")
        shop = await self._session.scalar(select(Vendor).where(Vendor.id == vendor_id, Vendor.area == area))
        if shop is None:
            await self._send_text(conversation, "That shop is unavailable. Reply *1* to select an area again.")
            return
        context = dict(conversation.context or {})
        context.update(selected_vendor_id=shop.id, selected_shop_name=shop.stall_name)
        conversation.context = context
        await self._show_items(conversation)

    async def _choose_menu_item(self, conversation: Conversation, command: str) -> None:
        """Persist a selected item and offer WhatsApp list-based pickup-time choices."""
        try:
            item_id = int(command.removeprefix("menu:"))
        except ValueError:
            await self._send_text(conversation, "That menu selection is invalid. Reply *1* to view the menu again.")
            return
        item = await self._session.scalar(select(MenuItem).where(MenuItem.id == item_id, MenuItem.available.is_(True)))
        if item is None:
            await self._send_text(conversation, "That item is no longer available. Reply *1* to view the current menu.")
            return
        context = dict(conversation.context or {})
        if context.get("selected_vendor_id") != item.vendor_id:
            await self._send_text(conversation, "Please select an item from the shop menu shown.")
            return
        context.update(selected_menu_item_id=item.id, selected_item_name=item.item_name)
        conversation.context = context
        conversation.state = ConversationState.SELECTING_PICKUP_TIME
        await self._session.commit()
        response = await self._client.send_list_message(
            conversation.phone_number,
            f"You selected {item.item_name}. Choose a pickup time:",
            "Pickup time",
            [{"title": "Available pickup times", "rows": [
                {"id": "pickup:12:30", "title": "12:30 PM"},
                {"id": "pickup:13:00", "title": "1:00 PM"},
                {"id": "pickup:13:30", "title": "1:30 PM"},
            ]}],
        )
        await self._record_outgoing(conversation, "interactive_list", "Choose pickup time", response)

    async def _choose_pickup_time(self, conversation: Conversation, command: str) -> None:
        """Persist the pickup choice, create order, and send Razorpay payment link."""
        selected_time = command.removeprefix("pickup:")
        if selected_time not in {"12:30", "13:00", "13:30"}:
            await self._send_text(conversation, "Please select one of the pickup times shown in the list.")
            return
        
        context = dict(conversation.context or {})
        context["pickup_time"] = selected_time
        
        item_id = context.get("selected_menu_item_id")
        if not item_id:
            await self._send_text(conversation, "Session expired. Reply *1* to start again.")
            return
            
        item = await self._session.scalar(select(MenuItem).where(MenuItem.id == item_id))
        if not item:
            await self._send_text(conversation, "Item no longer available. Reply *1* to start again.")
            return

        from backend.models.student import Student
        from backend.models.order import Order, OrderItem, OrderStatus
        from backend.services.payment_service import PaymentService
        import uuid
        import datetime
        
        # Get or create student
        student = await self._session.scalar(select(Student).where(Student.phone == conversation.phone_number))
        if not student:
            student = Student(
                registration_number=f"WA-{conversation.phone_number}",
                name=conversation.display_name or "WhatsApp User",
                phone=conversation.phone_number,
                password_hash="whatsapp_user"
            )
            self._session.add(student)
            await self._session.flush()

        # Generate order number
        order_number = f"ORD-{uuid.uuid4().hex[:8].upper()}"
        
        # Calculate pickup time
        now = datetime.datetime.now(datetime.timezone.utc)
        pickup_hour, pickup_minute = map(int, selected_time.split(':'))
        pickup_dt = now.replace(hour=pickup_hour, minute=pickup_minute, second=0, microsecond=0)
        if pickup_dt < now:
            pickup_dt += datetime.timedelta(days=1)
            
        # Create Order
        order = Order(
            order_number=order_number,
            student_id=student.id,
            status=OrderStatus.PENDING,
            pickup_time=pickup_dt,
            total_price=item.price
        )
        self._session.add(order)
        await self._session.flush()
        
        # Create OrderItem
        order_item = OrderItem(
            order_id=order.id,
            menu_item_id=item.id,
            quantity=1,
            unit_price=item.price,
            subtotal=item.price
        )
        self._session.add(order_item)
        await self._session.flush()

        try:
            payment_service = PaymentService()
            payment_link = payment_service.generate_payment_link(
                amount_inr=float(item.price),
                reference_id=order_number,
                description=f"Order {order_number} for {item.item_name}",
                customer_phone=conversation.phone_number
            )
            
            context["order_number"] = order_number
            conversation.context = context
            conversation.state = ConversationState.WAITING_FOR_PAYMENT
            await self._session.commit()
            
            display_time = {"12:30": "12:30 PM", "13:00": "1:00 PM", "13:30": "1:30 PM"}[selected_time]
            await self._send_text(
                conversation,
                f"Almost there! Your pickup time is {display_time}.\n\n"
                f"Total for {item.item_name}: ₹{item.price}\n\n"
                f"Please pay using this link to confirm your booking:\n{payment_link}"
            )
        except Exception as e:
            logger.error("Error generating payment link: %s", str(e), exc_info=True)
            await self._session.rollback()
            await self._send_text(conversation, "Sorry, we could not generate a payment link. Please try again later.")

    async def _advance_state(self, conversation: Conversation, raw_body: str) -> None:
        """Apply a basic durable state transition and emit an automated reply."""
        command = raw_body.strip().lower()
        try:
            if command in {"hi", "hello", "hey", "start", "menu", "1", "view_menu"}:
                await self._show_menu(conversation)
            elif command in {"2", "order", "order_food"}:
                await self._show_menu(conversation)
            elif command in {"3", "track", "track_order"}:
                conversation.state = ConversationState.TRACKING_ORDER
                await self._session.commit()
                await self._send_text(conversation, "Please send your order ID, for example *LPU202600001*.")
            elif command in {"4", "help"}:
                conversation.state = ConversationState.IDLE
                await self._session.commit()
                await self._send_text(conversation, "Send *1* to select an area and start an order, or *3* to track an order.")
            elif command.startswith("area:"):
                await self._choose_area(conversation, raw_body.strip())
            elif command.startswith("shop:"):
                await self._choose_shop(conversation, command)
            elif command.startswith("shops:"):
                await self._show_shops(conversation, int(command.removeprefix("shops:")))
            elif command.startswith("items:"):
                await self._show_items(conversation, int(command.removeprefix("items:")))
            elif command.startswith("menu:"):
                await self._choose_menu_item(conversation, command)
            elif command.startswith("pickup:"):
                await self._choose_pickup_time(conversation, command)
            else:
                await self._send_text(conversation, "I didn't understand that. Reply *1* for menu, *2* to order, *3* to track, or *4* for help.")
        except WhatsAppAPIError:
            logger.error("Unable to send WhatsApp automated reply", exc_info=True)
