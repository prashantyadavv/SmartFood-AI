# WhatsApp Cloud API setup and testing

Set the WhatsApp variables in the repository-root `.env` file. In the Meta App Dashboard, configure the callback URL as `https://<public-host>/webhook` and use the same `WHATSAPP_VERIFY_TOKEN` value. Subscribe the WhatsApp Business Account to the `messages` field.

For local testing, expose the API over HTTPS with a tunnel such as ngrok, then set the tunnel URL as the callback URL. Add your personal WhatsApp number as a test recipient in the Meta dashboard, send `Hi` to the Meta test number, and inspect the API logs for the inbound/outbound message records.

Verify the callback manually:

```bash
curl -G "http://localhost:8000/webhook" \
  --data-urlencode "hub.mode=subscribe" \
  --data-urlencode "hub.verify_token=your-verify-token" \
  --data-urlencode "hub.challenge=1158201444"
```

Test a text-message payload locally (leave `WHATSAPP_APP_SECRET` unset for this test):

```bash
curl -X POST "http://localhost:8000/webhook" \
  -H "Content-Type: application/json" \
  -d '{"object":"whatsapp_business_account","entry":[{"id":"123","changes":[{"field":"messages","value":{"messaging_product":"whatsapp","contacts":[{"profile":{"name":"Aarav"},"wa_id":"919876543210"}],"messages":[{"from":"919876543210","id":"wamid.example","timestamp":"1721451600","type":"text","text":{"body":"Hi"}}]}}]}]}'
```

When configured with real credentials, the service marks the inbound message as read and responds with interactive menu buttons. Meta retries failed webhooks; duplicate `wamid` identifiers are stored only once.
