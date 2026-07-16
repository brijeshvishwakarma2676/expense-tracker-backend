import logging
import multiprocessing
import platform

import uvicorn
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi.errors import RateLimitExceeded
from sqlalchemy.exc import IntegrityError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.deps import limiter
from app.api.v1 import analytics, auth, budgets, categories, expenses, health
from app.core.config import settings
from app.core.exceptions import AppError
from app.core.logging import RequestIdMiddleware, configure_logging
from app.core.time import utc_now_iso

configure_logging()
logger = logging.getLogger("app")

GENERIC_ERROR_MESSAGE = "Something went wrong on our side. Try again."

# FastAPI's exc.errors() loc/type pairs mapped to the exact copy in §12's validation matrix,
# for pydantic's own built-in error types (missing/type_error) which don't carry a custom message.
VALIDATION_MESSAGES: dict[tuple, str] = {}


def _extract_field_message(err: dict) -> str:
    # Our field_validators raise plain ValueError with the exact §12 copy; pydantic-core wraps
    # it as {"type": "value_error", "ctx": {"error": <the ValueError>}, "msg": "Value error, <msg>"}.
    # Prefer the original exception's clean text over the prefixed "msg" string.
    ctx_error = err.get("ctx", {}).get("error")
    if ctx_error is not None:
        return str(ctx_error)
    return VALIDATION_MESSAGES.get((tuple(err["loc"]), err["type"]), err.get("msg", "This field is invalid."))


def _error_response(request: Request, status_code: int, code: str, message: str, details: dict | None) -> JSONResponse:
    request_id = getattr(request.state, "request_id", None)
    return JSONResponse(
        status_code=status_code,
        content={"error": {"code": code, "message": message, "details": details, "request_id": request_id}},
    )


def create_app() -> FastAPI:
    app = FastAPI(title="Expense Tracker API", version="1.0.0", openapi_url="/api/v1/openapi.json")

    app.state.limiter = limiter
    app.add_middleware(RequestIdMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(AppError)
    async def handle_app_error(request: Request, exc: AppError) -> JSONResponse:
        logger.info("app_error", extra={"code": exc.code, "path": request.url.path})
        return _error_response(request, exc.status_code, exc.code, exc.message, exc.details)

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        fields: dict[str, str] = {}
        for err in exc.errors():
            field = str(err["loc"][-1])
            fields[field] = _extract_field_message(err)
        logger.info("validation_error", extra={"path": request.url.path, "fields": list(fields.keys())})
        return _error_response(request, 422, "VALIDATION_ERROR", "Check the highlighted fields.", {"fields": fields})

    @app.exception_handler(IntegrityError)
    async def handle_integrity_error(request: Request, exc: IntegrityError) -> JSONResponse:
        # A DB-level constraint hit means a service-layer check was bypassed — a bug, not user input.
        logger.error("integrity_error", exc_info=exc, extra={"path": request.url.path})
        return _error_response(request, 500, "INTERNAL_ERROR", GENERIC_ERROR_MESSAGE, None)

    @app.exception_handler(RateLimitExceeded)
    async def handle_rate_limit(request: Request, exc: RateLimitExceeded) -> JSONResponse:
        logger.warning("rate_limited", extra={"path": request.url.path})
        return _error_response(request, 429, "RATE_LIMITED", "Too many requests. Try again shortly.", None)

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_exception(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        if exc.status_code == 404:
            return _error_response(request, 404, "NOT_FOUND", "The requested resource was not found.", None)
        logger.error("http_exception", extra={"path": request.url.path, "status": exc.status_code})
        return _error_response(request, exc.status_code, "INTERNAL_ERROR", GENERIC_ERROR_MESSAGE, None)

    @app.exception_handler(Exception)
    async def handle_unhandled(request: Request, exc: Exception) -> JSONResponse:
        logger.error("unhandled_exception", exc_info=exc, extra={"path": request.url.path})
        return _error_response(request, 500, "INTERNAL_ERROR", GENERIC_ERROR_MESSAGE, None)

    app.include_router(health.router, prefix="/api/v1", tags=["health"])
    app.include_router(auth.router, prefix="/api/v1/auth", tags=["auth"])
    app.include_router(categories.router, prefix="/api/v1/categories", tags=["categories"])
    app.include_router(budgets.router, prefix="/api/v1/budgets", tags=["budgets"])
    app.include_router(expenses.router, prefix="/api/v1/expenses", tags=["expenses"])
    app.include_router(analytics.router, prefix="/api/v1/analytics", tags=["analytics"])

    return app


app = create_app()

if __name__ == "__main__":
    is_prod = settings.env == "prod"

    if platform.system() == "Linux":
        from gunicorn.app.wsgiapp import WSGIApplication

        class StandaloneApplication(WSGIApplication):
            def __init__(self, app_uri, options=None):
                self.options = options or {}
                self.app_uri = app_uri
                super().__init__()

            def load_config(self):
                config = {key: value for key, value in self.options.items() if key in self.cfg.settings and value is not None}
                for key, value in config.items():
                    self.cfg.set(key.lower(), value)

        options = {
            "bind": f"0.0.0.0:{settings.port}",
            "workers": multiprocessing.cpu_count(),
            "worker_class": "uvicorn.workers.UvicornWorker",
            "accesslog": "-",
        }
        StandaloneApplication("main:app", options).run()
    else:
        uvicorn.run(app="main:app", host="0.0.0.0", port=settings.port, reload=not is_prod)
