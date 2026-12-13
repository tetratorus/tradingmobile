"""K+ Invest API Gateway (port 8080).

Proxies /public/*, /protect/*, and /secure/* to the 8 domain microservices
and exposes an aggregated GET /health endpoint.
"""

from __future__ import annotations

import asyncio
import logging
import os
import time
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import AsyncIterator, Dict, List, Optional, Tuple

import httpx
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware

logger = logging.getLogger("kinvest.gateway")
if not logger.handlers:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    )

HOP_BY_HOP_HEADERS = frozenset(
    {
        "connection",
        "keep-alive",
        "proxy-authenticate",
        "proxy-authorization",
        "te",
        "trailers",
        "transfer-encoding",
        "upgrade",
        "host",
        "content-length",
        "content-encoding",
    }
)


@dataclass(frozen=True)
class ServiceConfig:
    service_id: str
    default_port: int
    env_var: str
    prefixes: Tuple[str, ...]


SERVICE_CONFIGS: Tuple[ServiceConfig, ...] = (
    ServiceConfig(
        service_id="auth-kyc",
        default_port=8001,
        env_var="AUTH_KYC_URL",
        prefixes=("/public/auth", "/protect/auth", "/secure/profile", "/secure/kyc"),
    ),
    ServiceConfig(
        service_id="cash-transfer",
        default_port=8002,
        env_var="CASH_TRANSFER_URL",
        prefixes=("/secure/save", "/secure/transfer"),
    ),
    ServiceConfig(
        service_id="fx-fcd",
        default_port=8003,
        env_var="FX_FCD_URL",
        prefixes=("/public/fx", "/secure/fx", "/secure/fcd"),
    ),
    ServiceConfig(
        service_id="equities-market",
        default_port=8004,
        env_var="EQUITIES_MARKET_URL",
        prefixes=("/public/market", "/secure/stock-order", "/secure/watchlist"),
    ),
    ServiceConfig(
        service_id="funds-dca",
        default_port=8005,
        env_var="FUNDS_DCA_URL",
        prefixes=("/public/funds", "/secure/funds", "/secure/dca"),
    ),
    ServiceConfig(
        service_id="gold",
        default_port=8006,
        env_var="GOLD_URL",
        prefixes=("/public/gold", "/secure/gold"),
    ),
    ServiceConfig(
        service_id="cards",
        default_port=8007,
        env_var="CARDS_URL",
        prefixes=("/secure/card",),
    ),
    ServiceConfig(
        service_id="portfolio-social",
        default_port=8008,
        env_var="PORTFOLIO_SOCIAL_URL",
        prefixes=("/secure/portfolio", "/secure/social", "/secure/missions", "/secure/audit"),
    ),
)

# Longest prefix first to guarantee unambiguous matching.
PREFIX_ROUTES: List[Tuple[str, ServiceConfig]] = sorted(
    [(prefix, cfg) for cfg in SERVICE_CONFIGS for prefix in cfg.prefixes],
    key=lambda item: len(item[0]),
    reverse=True,
)


def get_service_url(cfg: ServiceConfig) -> str:
    explicit = os.getenv(cfg.env_var) or os.getenv(f"SERVICE_{cfg.env_var}")
    if explicit:
        return explicit.rstrip("/")
    default_host = os.getenv("KINVEST_SERVICE_HOST", "127.0.0.1")
    return f"http://{default_host}:{cfg.default_port}"


def resolve_service(path: str) -> Optional[ServiceConfig]:
    for prefix, cfg in PREFIX_ROUTES:
        if path == prefix or path.startswith(prefix + "/"):
            return cfg
    return None


def _filter_headers(headers: httpx.Headers | Dict[str, str]) -> Dict[str, str]:
    return {
        k: v
        for k, v in headers.items()
        if k.lower() not in HOP_BY_HOP_HEADERS
    }


def create_gateway_app(http_client: Optional[httpx.AsyncClient] = None) -> FastAPI:
    """Create the K+ Invest API Gateway FastAPI application."""

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if http_client is not None:
            app.state.http_client = http_client
            yield
            return

        async with httpx.AsyncClient(
            timeout=httpx.Timeout(15.0, connect=3.0),
            follow_redirects=False,
        ) as client:
            app.state.http_client = client
            yield

    app = FastAPI(
        title="K+ Invest API Gateway",
        version="1.0.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/", tags=["gateway"])
    async def root() -> dict:
        return {
            "service": "gateway",
            "version": "1.0.0",
            "port": int(os.getenv("PORT", "8080")),
            "health": "/health",
            "routes": [
                {
                    "service": cfg.service_id,
                    "url": get_service_url(cfg),
                    "prefixes": list(cfg.prefixes),
                }
                for cfg in SERVICE_CONFIGS
            ],
        }

    @app.get("/health", tags=["health"])
    async def aggregated_health(request: Request) -> dict:
        client: httpx.AsyncClient = request.app.state.http_client

        async def check_one(cfg: ServiceConfig) -> Tuple[str, dict]:
            base_url = get_service_url(cfg)
            start = time.perf_counter()
            try:
                resp = await client.get(f"{base_url}/health", timeout=2.5)
                latency_ms = round((time.perf_counter() - start) * 1000.0, 1)
                if resp.status_code == 200:
                    payload = resp.json()
                    return cfg.service_id, {
                        "status": payload.get("status", "ok"),
                        "url": base_url,
                        "latency_ms": latency_ms,
                        "port": payload.get("port", cfg.default_port),
                        "version": payload.get("version", "1.0.0"),
                    }
                return cfg.service_id, {
                    "status": "unhealthy",
                    "url": base_url,
                    "latency_ms": latency_ms,
                    "http_status": resp.status_code,
                }
            except Exception as exc:
                latency_ms = round((time.perf_counter() - start) * 1000.0, 1)
                return cfg.service_id, {
                    "status": "unreachable",
                    "url": base_url,
                    "latency_ms": latency_ms,
                    "error": str(exc),
                }

        results = await asyncio.gather(*(check_one(cfg) for cfg in SERVICE_CONFIGS))
        services_map = dict(results)
        healthy_count = sum(1 for item in services_map.values() if item.get("status") == "ok")
        total_count = len(SERVICE_CONFIGS)
        return {
            "status": "ok" if healthy_count == total_count else "degraded",
            "service": "gateway",
            "version": "1.0.0",
            "port": int(os.getenv("PORT", "8080")),
            "healthy_count": healthy_count,
            "total_count": total_count,
            "services": services_map,
        }

    async def _proxy_request(request: Request) -> Response:
        path = request.url.path
        cfg = resolve_service(path)
        if cfg is None:
            raise HTTPException(
                status_code=404,
                detail=f"No upstream service registered for path '{path}'",
            )

        base_url = get_service_url(cfg)
        target_url = f"{base_url}{path}"
        if request.url.query:
            target_url = f"{target_url}?{request.url.query}"

        body = await request.body()
        headers = _filter_headers(dict(request.headers))
        headers["x-forwarded-for"] = request.client.host if request.client else "unknown"
        headers["x-gateway-service"] = cfg.service_id

        client: httpx.AsyncClient = request.app.state.http_client
        start = time.perf_counter()
        try:
            upstream_resp = await client.request(
                method=request.method,
                url=target_url,
                headers=headers,
                content=body if body else None,
            )
        except httpx.RequestError as exc:
            logger.warning("Gateway proxy error -> %s (%s): %s", cfg.service_id, target_url, exc)
            raise HTTPException(
                status_code=502,
                detail=f"Upstream service '{cfg.service_id}' unreachable: {exc}",
            ) from exc

        elapsed_ms = (time.perf_counter() - start) * 1000.0
        logger.info(
            "gateway %s %s -> %s %d (%.1fms)",
            request.method,
            path,
            cfg.service_id,
            upstream_resp.status_code,
            elapsed_ms,
        )

        response_headers = _filter_headers(upstream_resp.headers)
        response_headers["x-upstream-service"] = cfg.service_id
        return Response(
            content=upstream_resp.content,
            status_code=upstream_resp.status_code,
            headers=response_headers,
            media_type=upstream_resp.headers.get("content-type"),
        )

    @app.api_route(
        "/public/{rest:path}",
        methods=["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD"],
        include_in_schema=False,
    )
    async def proxy_public(request: Request, rest: str) -> Response:
        return await _proxy_request(request)

    @app.api_route(
        "/protect/{rest:path}",
        methods=["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD"],
        include_in_schema=False,
    )
    async def proxy_protect(request: Request, rest: str) -> Response:
        return await _proxy_request(request)

    @app.api_route(
        "/secure/{rest:path}",
        methods=["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD"],
        include_in_schema=False,
    )
    async def proxy_secure(request: Request, rest: str) -> Response:
        return await _proxy_request(request)

    return app


app = create_gateway_app()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        app,
        host="0.0.0.0",
        port=int(os.getenv("PORT", "8080")),
    )
