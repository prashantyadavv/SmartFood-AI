"""Razorpay webhook handler for payment confirmations."""

import hmac
import hashlib
import logging
from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.config.settings import get_settings
from backend.database.session import get_db_session
from backend.models.order import Order, OrderStatus
from backend.models.conversation import Conversation
from backend.services.whatsapp_service import WhatsAppService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/razorpay-webhook", tags=["webhooks"])


def verify_razorpay_signature(payload_body: bytes, signature: str, secret: str) -> bool:
    """Verify the HMAC SHA256 signature from Razorpay."""
    expected_signature = hmac.new(
        key=secret.encode("utf-8"),
        msg=payload_body,
        digestmod=hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(expected_signature, signature)


@router.post("")
async def razorpay_webhook(
    request: Request,
    x_razorpay_signature: str = Header(None),
    session: AsyncSession = Depends(get_db_session)
) -> dict[str, Any]:
    """Handle incoming Razorpay webhooks."""
    settings = get_settings()
    
    if not settings.razorpay_webhook_secret:
        logger.warning("Razorpay webhook received but secret is not configured")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Webhook not configured")

    if not x_razorpay_signature:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Missing signature header")

    payload_body = await request.body()
    
    if not verify_razorpay_signature(payload_body, x_razorpay_signature, settings.razorpay_webhook_secret):
        logger.warning("Invalid Razorpay webhook signature")
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid signature")

    payload = await request.json()
    event = payload.get("event")
    
    if event == "payment.link.paid":
        payment_link = payload.get("payload", {}).get("payment_link", {}).get("entity", {})
        reference_id = payment_link.get("reference_id")
        
        if not reference_id:
            logger.warning("Razorpay webhook payment.link.paid missing reference_id")
            return {"status": "ignored"}
            
        # Find the order
        order = await session.scalar(select(Order).where(Order.order_number == reference_id))
        if not order:
            logger.error("Razorpay payment received for unknown order: %s", reference_id)
            return {"status": "error", "detail": "Order not found"}
            
        if order.status != OrderStatus.PENDING:
            logger.info("Order %s already processed (status: %s)", reference_id, order.status)
            return {"status": "ok"}
            
        # Confirm the order
        order.status = OrderStatus.CONFIRMED
        
        # We need the conversation to send a WhatsApp message
        # We can find conversation by student phone
        from backend.models.student import Student
        student = await session.scalar(select(Student).where(Student.id == order.student_id))
        
        if student:
            conversation = await session.scalar(select(Conversation).where(Conversation.phone_number == student.phone))
            if conversation:
                # Generate token number
                # A simple token could be the last 6 chars of the order_number, or LPU2026 + ID
                token_number = f"LPU2026{order.id:04d}"
                
                whatsapp = WhatsAppService()
                await whatsapp.send_text_message(
                    conversation.phone_number,
                    f"🎉 Payment successful!\n\n"
                    f"Your Order {order.order_number} is Confirmed.\n\n"
                    f"Your Token Number is: *{token_number}*\n\n"
                    f"Track it anytime by replying with *3*."
                )
                
        await session.commit()
        logger.info("Order %s confirmed via Razorpay webhook", reference_id)

    return {"status": "ok"}
