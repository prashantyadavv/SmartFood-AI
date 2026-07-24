# SmartFood AI - WhatsApp Food Ordering Bot

SmartFood AI is a full-stack WhatsApp-based food ordering platform. It allows users to view menus, select shops, place orders, and make payments directly through WhatsApp. It also features a web-based dashboard for vendors to manage their shops and track incoming orders.

## Features

- **WhatsApp Chatbot Interface**: Built with the Meta WhatsApp Cloud API for interactive messages (lists, buttons) and seamless conversational flow.
- **Razorpay Integration**: Automatically generates unique payment links for orders and confirms them via Razorpay Webhooks.
- **FastAPI Backend**: A high-performance async Python backend using SQLAlchemy (with async SQLite) for robust database management.
- **Vendor Dashboard**: A modern, dark-themed React dashboard (Vite + Tailwind CSS) for vendors to view their active orders and manage menu items.
- **Stateful Conversations**: Remembers user flow (Area Selection -> Shop Selection -> Item Selection -> Pickup Time -> Payment) using a durable SQLite database.

## Prerequisites

- **Python 3.10+**
- **Node.js 18+**
- A **Meta Developer Account** (for WhatsApp API credentials)
- A **Razorpay Account** (for payment integration)
- **Ngrok** (for local webhook forwarding)

## Setup & Installation

### 1. Clone the repository
```bash
git clone <your-repository-url>
cd <repository-name>
```

### 2. Backend Setup
Create a virtual environment and install Python dependencies:
```bash
python -m venv .venv

# On Windows
.venv\Scripts\activate
# On Mac/Linux
source .venv/bin/activate

pip install -r requirements.txt
```

### 3. Frontend Setup
Navigate to the frontend folder and install npm packages:
```bash
cd frontend
npm install
cd ..
```

### 4. Environment Variables
Create a `.env` file in the root directory and add the following keys (DO NOT commit your actual secrets to Git):
```env
APP_NAME="SmartFood AI"
APP_VERSION="0.1.0"
ENVIRONMENT=development
DEBUG=true
API_V1_PREFIX=/api/v1
CORS_ORIGINS='["http://localhost:5173"]'
DATABASE_URL="sqlite+aiosqlite:///./database/food_menus.db"
JWT_SECRET_KEY="replace-with-a-long-random-secret"

# Meta WhatsApp Cloud API
WHATSAPP_ACCESS_TOKEN="your_meta_temporary_or_permanent_token"
WHATSAPP_PHONE_NUMBER_ID="your_whatsapp_phone_number_id"
WHATSAPP_VERIFY_TOKEN="your_custom_verify_token"
WHATSAPP_API_VERSION="v23.0"

# Razorpay Integration
RAZORPAY_KEY_ID="your_razorpay_key_id"
RAZORPAY_KEY_SECRET="your_razorpay_key_secret"
RAZORPAY_WEBHOOK_SECRET="your_custom_razorpay_webhook_secret"
```

## Running the Application Locally

Since this app relies on webhooks from Meta and Razorpay, you need to expose your local server to the internet using Ngrok.

### 1. Start Ngrok
```bash
ngrok http 8000
```
*Note your forwarding URL (e.g., `https://your-url.ngrok-free.dev`).*

### 2. Start the FastAPI Backend
Open a new terminal, activate your virtual environment, and run:
```bash
python -m uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload
```

### 3. Start the Frontend Dashboard
Open a third terminal, navigate to the frontend directory, and run:
```bash
cd frontend
npm run dev
```

## Configuring Webhooks

**WhatsApp Webhook:**
- Go to your Meta Developer Portal -> WhatsApp -> Configuration.
- Edit the webhook to point to `https://your-url.ngrok-free.dev/webhook`
- Enter the `WHATSAPP_VERIFY_TOKEN` you set in your `.env`.

**Razorpay Webhook:**
- Go to your Razorpay Dashboard -> Account & Settings -> Webhooks.
- Add a new webhook pointing to `https://your-url.ngrok-free.dev/razorpay-webhook`.
- Enter the `RAZORPAY_WEBHOOK_SECRET` you set in your `.env`.
- Select the `payment.link.paid` event.

## Project Structure
- `/backend`: FastAPI application, database models, schemas, routing, and webhook handlers.
- `/frontend`: React + Vite web dashboard.
- `/database`: Local SQLite database storage.

## License
MIT License
