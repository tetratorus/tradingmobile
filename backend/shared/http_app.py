"""FastAPI application factory with CORS, /health, SQLite init, and request logging."""

from __future__ import annotations

import logging
import time
from contextlib import asynccontextmanager
from typing import AsyncIterator, Optional

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware

from backend.shared.db import init_db, log_audit

logger = logging.getLogger("kinvest.http")
if not logger.handlers:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    )


def create_app(
    service_name: str,
    title: str,
    version: str = "1.0.0",
    port: Optional[int] = None,
    init_database: bool = True,
) -> FastAPI:
    """Create a configured FastAPI service with CORS, /health, and request audit logging."""

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        if init_database:
            init_db()
        yield

    app = FastAPI(title=title, version=version, lifespan=lifespan)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def request_logging_middleware(request: Request, call_next) -> Response:
        start = time.perf_counter()
        status_code = 500
        try:
            response = await call_next(request)
            status_code = response.status_code
            return response
        finally:
            duration_ms = (time.perf_counter() - start) * 1000.0
            path = request.url.path
            logger.info(
                "%s %s %s -> %d (%.1fms)",
                service_name,
                request.method,
                path,
                status_code,
                duration_ms,
            )
            if init_database and path != "/health":
                log_audit(service_name, request.method, path, status_code, duration_ms)

    @app.get("/health", tags=["health"])
    def health() -> dict:
        return {
            "status": "ok",
            "service": service_name,
            "version": version,
            "port": port,
        }

    return app
