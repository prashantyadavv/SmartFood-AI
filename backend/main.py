"""FastAPI application entry point for SmartFood AI."""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import RedirectResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from backend.api.router import api_router
from backend.config.logging import configure_logging
from backend.config.settings import get_settings
from backend.database.base import Base
from backend.database.session import engine
from backend.middleware.exceptions import register_exception_handlers
from backend.webhooks.whatsapp import router as whatsapp_webhook_router
from backend.webhooks.razorpay import router as razorpay_webhook_router


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Initialize and release application-scoped resources."""
    configure_logging()
    # Local SQLite development does not use the production migration workflow.
    # Create missing tables so webhook conversations can be persisted immediately.
    if get_settings().environment == "development":
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
    yield
    await engine.dispose()


def create_application() -> FastAPI:
    """Create the configured SmartFood AI ASGI application."""
    settings = get_settings()
    application = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        debug=settings.debug,
        lifespan=lifespan,
        openapi_url=f"{settings.api_v1_prefix}/openapi.json",
        docs_url="/docs" if settings.debug else None,
        redoc_url="/redoc" if settings.debug else None,
    )
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "Accept", "X-Vendor-ID"],
    )
    register_exception_handlers(application)
    application.include_router(api_router, prefix=settings.api_v1_prefix)
    application.include_router(whatsapp_webhook_router)
    application.include_router(razorpay_webhook_router)
    application.mount(
        "/app",
        StaticFiles(directory=Path(__file__).resolve().parent.parent / "frontend" / "dist", html=True),
        name="frontend",
    )

    @application.get("/", include_in_schema=False)
    async def open_application() -> RedirectResponse:
        """Open the web application when the server root URL is used."""
        return RedirectResponse(url="/app", status_code=307)

    return application


app = create_application()
