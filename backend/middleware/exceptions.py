"""Consistent API exception responses."""

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette import status

logger = logging.getLogger(__name__)


def register_exception_handlers(application: FastAPI) -> None:
    """Attach standard exception handlers to an application instance."""

    @application.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        _: Request, exception: RequestValidationError
    ) -> JSONResponse:
        errors: list[dict[str, Any]] = exception.errors()
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content={"detail": "Request validation failed", "errors": errors},
        )

    @application.exception_handler(Exception)
    async def unhandled_exception_handler(_: Request, exception: Exception) -> JSONResponse:
        logger.exception("Unhandled application error", exc_info=exception)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"detail": "An unexpected error occurred"},
        )
