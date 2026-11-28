from __future__ import annotations

from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.v1.router import api_router
from app.core.config import Settings, get_settings
from app.core.exceptions import AppError
from app.db.connection import DatabaseManager
from app.services import auth_service


def _format_loc(loc: tuple[Any, ...] | list[Any]) -> str:
    parts = [str(p) for p in loc if p not in ("body", "query", "path", "header")]
    return ".".join(parts) if parts else "request"


def create_app(settings: Settings | None = None) -> FastAPI:
    """FastAPI application factory."""
    resolved_settings = settings or get_settings()
    db_manager = DatabaseManager(resolved_settings.database_path)

    @asynccontextmanager
    async def lifespan(app_instance: FastAPI):
        app_instance.state.db.init_db()
        auth_service.seed_admin_if_configured(
            app_instance.state.db, app_instance.state.settings
        )
        yield

    application = FastAPI(
        title="Banking Application MVP API",
        version="0.1.0",
        lifespan=lifespan,
    )
    application.state.settings = resolved_settings
    application.state.db = db_manager

    application.add_middleware(
        CORSMiddleware,
        allow_origins=resolved_settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @application.exception_handler(AppError)
    async def handle_app_error(_request: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content=exc.to_payload())

    @application.exception_handler(RequestValidationError)
    async def handle_validation_error(
        _request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        details: list[dict[str, str]] = []
        raw_errors = exc.errors()
        for err in raw_errors:
            field = _format_loc(err.get("loc", ()))
            reason = str(err.get("msg", "Invalid value."))
            if reason.startswith("Value error, "):
                reason = reason[len("Value error, ") :]
            details.append({"field": field, "reason": reason})

        code = "VALIDATION_ERROR"
        message = "Request validation failed."
        if (
            len(raw_errors) == 1
            and details[0]["field"] == "amount"
            and raw_errors[0].get("type") != "missing"
        ):
            code = "INVALID_AMOUNT"
            message = details[0]["reason"]

        return JSONResponse(
            status_code=422,
            content={
                "error": {
                    "code": code,
                    "message": message,
                    "details": details,
                }
            },
        )

    @application.exception_handler(StarletteHTTPException)
    async def handle_http_exception(
        _request: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        code_map = {
            401: "UNAUTHENTICATED",
            403: "FORBIDDEN",
            404: "NOT_FOUND",
            405: "METHOD_NOT_ALLOWED",
            409: "CONFLICT",
            422: "VALIDATION_ERROR",
        }
        code = code_map.get(exc.status_code, "HTTP_ERROR")
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error": {
                    "code": code,
                    "message": str(exc.detail),
                    "details": [],
                }
            },
        )

    @application.exception_handler(Exception)
    async def handle_unexpected_error(
        _request: Request, _exc: Exception
    ) -> JSONResponse:
        return JSONResponse(
            status_code=500,
            content={
                "error": {
                    "code": "INTERNAL_ERROR",
                    "message": "An unexpected internal error occurred.",
                    "details": [],
                }
            },
        )

    application.include_router(api_router)
    return application


def __getattr__(name: str) -> Any:
    if name == "app":
        return create_app()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
