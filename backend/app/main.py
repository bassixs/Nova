"""FastAPI application factory and ASGI entrypoint."""

import logging
import time
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response

from app.api.v1.router import api_v1_router
from app.core.config import Settings, get_settings
from app.core.errors import register_exception_handlers, request_id_ctx
from app.core.logging import configure_logging
from app.db.session import create_engine_and_sessionmaker

logger = logging.getLogger("novalab.http")


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create and configure the NOVA LAB FastAPI application."""
    app_settings = settings or get_settings()
    configure_logging(app_settings.log_level)

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        engine, session_factory = create_engine_and_sessionmaker(app_settings.database_url)
        application.state.settings = app_settings
        application.state.engine = engine
        application.state.session_factory = session_factory
        try:
            yield
        finally:
            await engine.dispose()

    application = FastAPI(
        title="NOVA LAB API",
        version=app_settings.app_version,
        lifespan=lifespan,
    )
    application.state.settings = app_settings
    application.dependency_overrides[get_settings] = lambda: app_settings

    @application.middleware("http")
    async def request_context_middleware(request: Request, call_next) -> Response:
        req_id = f"req_{uuid.uuid4().hex[:12]}"
        token = request_id_ctx.set(req_id)
        start = time.perf_counter()
        status_code = 500
        try:
            response = await call_next(request)
            status_code = response.status_code
            response.headers["X-Request-Id"] = req_id
            return response
        finally:
            duration_ms = round((time.perf_counter() - start) * 1000, 2)
            logger.info(
                "HTTP request processed",
                extra={
                    "extra_data": {
                        "method": request.method,
                        "path": request.url.path,
                        "status_code": status_code,
                        "duration_ms": duration_ms,
                    }
                },
            )
            request_id_ctx.reset(token)

    register_exception_handlers(application)
    application.include_router(api_v1_router)
    return application


app = create_app()
