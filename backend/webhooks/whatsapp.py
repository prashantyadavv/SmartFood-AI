"""Meta WhatsApp Cloud API webhook verification and message intake."""

import hashlib
import hmac
import logging

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import JSONResponse, PlainTextResponse
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from backend.config.settings import get_settings
from backend.database.session import get_db_session
from backend.schemas.whatsapp import WhatsAppWebhookPayload
from backend.services.whatsapp_service import WhatsAppConversationService

logger = logging.getLogger(__name__)
router = APIRouter(tags=["whatsapp webhook"])


@router.get("/webhook", summary="Verify Meta WhatsApp webhook")
async def verify_webhook(
    hub_mode: str = Query(alias="hub.mode", examples=["subscribe"]),
    hub_verify_token: str = Query(alias="hub.verify_token", examples=["your-verify-token"]),
    hub_challenge: str = Query(alias="hub.challenge", examples=["1158201444"]),
) -> PlainTextResponse:
    """Return Meta's challenge only when the configured verification token matches."""
    settings = get_settings()
    if hub_mode == "subscribe" and hmac.compare_digest(hub_verify_token, settings.whatsapp_verify_token):
        logger.info("WhatsApp webhook verification succeeded")
        return PlainTextResponse(hub_challenge)
    logger.warning("WhatsApp webhook verification failed")
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Webhook verification failed")


def _validate_signature(raw_body: bytes, signature: str | None) -> None:
    """Validate Meta's HMAC signature when an app secret has been configured."""
    app_secret = get_settings().whatsapp_app_secret
    if not app_secret:
        return
    expected = "sha256=" + hmac.new(app_secret.encode(), raw_body, hashlib.sha256).hexdigest()
    if signature is None or not hmac.compare_digest(signature, expected):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid webhook signature")


@router.post(
    "/webhook",
    status_code=status.HTTP_200_OK,
    summary="Receive Meta WhatsApp webhook events",
    openapi_extra={
        "requestBody": {"required": True, "content": {"application/json": {"example": {
            "object": "whatsapp_business_account", "entry": [{"id": "123", "changes": [{"field": "messages", "value": {
                "messaging_product": "whatsapp", "contacts": [{"profile": {"name": "Aarav"}, "wa_id": "919876543210"}],
                "messages": [{"from": "919876543210", "id": "wamid.example", "timestamp": "1721451600", "type": "text", "text": {"body": "Hi"}}]
            }}]}]
        }}}},
    },
)
async def receive_webhook(request: Request, session: AsyncSession = Depends(get_db_session)) -> JSONResponse:
    """Validate, deduplicate, persist, and respond to supported inbound WhatsApp messages."""
    raw_body = await request.body()
    logger.info("Webhook POST received, body length: %d", len(raw_body))
    logger.info("Webhook raw body: %s", raw_body.decode("utf-8", errors="replace")[:1000])
    _validate_signature(raw_body, request.headers.get("X-Hub-Signature-256"))
    try:
        payload = WhatsAppWebhookPayload.model_validate_json(raw_body)
    except ValidationError as exception:
        logger.warning("Invalid WhatsApp webhook payload: %s", exception)
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid WhatsApp webhook payload") from exception
    if payload.object != "whatsapp_business_account":
        logger.info("Ignoring unsupported webhook object: %s", payload.object)
        return JSONResponse({"status": "ignored"})
    service = WhatsAppConversationService(session)
    messages = service.extract_messages(payload)
    logger.info("Extracted %d messages from webhook payload", len(messages))
    for incoming in messages:
        logger.info("Processing message: id=%s, from=%s, body=%s", incoming.message_id, incoming.phone_number, incoming.body)
        try:
            await service.process_incoming(incoming)
        except Exception as e:
            import traceback
            with open("webhook_error.log", "a") as f:
                f.write(f"Error {incoming.message_id}: {traceback.format_exc()}\n")
            logger.exception("Error processing incoming message %s", incoming.message_id)
    return JSONResponse({"status": "received"})
