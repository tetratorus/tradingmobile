"""Smoke tests for the K+ Invest API Gateway."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Dict

import httpx
from fastapi.testclient import TestClient

GATEWAY_PATH = Path(__file__).resolve().parent / "main.py"
spec = importlib.util.spec_from_file_location("kinvest_gateway_main", GATEWAY_PATH)
assert spec is not None and spec.loader is not None
gateway_mod = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = gateway_mod
spec.loader.exec_module(gateway_mod)


def _mock_transport(down_services: set[str] | None = None) -> httpx.MockTransport:
    down = down_services or set()
    port_to_service: Dict[int, str] = {
        cfg.default_port: cfg.service_id for cfg in gateway_mod.SERVICE_CONFIGS
    }

    def handler(request: httpx.Request) -> httpx.Response:
        service_id = port_to_service.get(request.url.port or 0, "unknown")
        if service_id in down:
            raise httpx.ConnectError(f"Connection refused for {service_id}")
        if request.url.path == "/health":
            return httpx.Response(
                200,
                json={
                    "status": "ok",
                    "service": service_id,
                    "version": "1.0.0",
                    "port": request.url.port,
                },
            )
        return httpx.Response(
            200,
            json={
                "upstream": service_id,
                "method": request.method,
                "path": request.url.path,
                "query": str(request.url.query),
                "auth": request.headers.get("authorization"),
                "body": request.content.decode("utf-8") if request.content else None,
            },
        )

    return httpx.MockTransport(handler)


def test_aggregated_health_all_ok() -> None:
    client_http = httpx.AsyncClient(transport=_mock_transport())
    app = gateway_mod.create_gateway_app(http_client=client_http)
    with TestClient(app) as client:
        resp = client.get("/health")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "ok"
        assert data["healthy_count"] == 8
        assert data["total_count"] == 8
        for cfg in gateway_mod.SERVICE_CONFIGS:
            assert data["services"][cfg.service_id]["status"] == "ok"


def test_aggregated_health_degraded_when_service_down() -> None:
    client_http = httpx.AsyncClient(transport=_mock_transport(down_services={"gold"}))
    app = gateway_mod.create_gateway_app(http_client=client_http)
    with TestClient(app) as client:
        resp = client.get("/health")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "degraded"
        assert data["healthy_count"] == 7
        assert data["services"]["gold"]["status"] == "unreachable"


def test_proxy_routes_all_8_domains() -> None:
    client_http = httpx.AsyncClient(transport=_mock_transport())
    app = gateway_mod.create_gateway_app(http_client=client_http)
    sample_routes = [
        ("POST", "/public/auth/demo-login", "auth-kyc"),
        ("GET", "/protect/auth/session", "auth-kyc"),
        ("GET", "/secure/profile", "auth-kyc"),
        ("GET", "/secure/kyc/status", "auth-kyc"),
        ("GET", "/secure/save/account", "cash-transfer"),
        ("GET", "/secure/transfer/banks", "cash-transfer"),
        ("GET", "/public/fx/rates", "fx-fcd"),
        ("POST", "/secure/fx/quote", "fx-fcd"),
        ("GET", "/secure/fcd/wallets", "fx-fcd"),
        ("GET", "/public/market/candles/NVDA?range=1M", "equities-market"),
        ("POST", "/secure/stock-order/us", "equities-market"),
        ("GET", "/secure/watchlist", "equities-market"),
        ("GET", "/public/funds", "funds-dca"),
        ("POST", "/secure/funds/buy", "funds-dca"),
        ("GET", "/secure/dca/plans", "funds-dca"),
        ("GET", "/public/gold/price", "gold"),
        ("POST", "/secure/gold/trade", "gold"),
        ("GET", "/secure/card", "cards"),
        ("GET", "/secure/card/transactions", "cards"),
        ("GET", "/secure/portfolio/summary", "portfolio-social"),
        ("GET", "/secure/social/gurus", "portfolio-social"),
        ("GET", "/secure/missions", "portfolio-social"),
        ("GET", "/secure/audit/logs", "portfolio-social"),
    ]
    with TestClient(app) as client:
        for method, path, expected_svc in sample_routes:
            resp = client.request(
                method,
                path,
                headers={"Authorization": "Bearer demo-kinvest-token"},
                json={"ping": True} if method == "POST" else None,
            )
            assert resp.status_code == 200, f"{method} {path} failed: {resp.text}"
            assert resp.headers.get("x-upstream-service") == expected_svc
            payload = resp.json()
            assert payload["upstream"] == expected_svc
            assert payload["auth"] == "Bearer demo-kinvest-token"


def test_unknown_prefix_returns_404_and_unreachable_returns_502() -> None:
    client_http = httpx.AsyncClient(transport=_mock_transport(down_services={"cards"}))
    app = gateway_mod.create_gateway_app(http_client=client_http)
    with TestClient(app) as client:
        r404 = client.get("/secure/unknown/thing")
        assert r404.status_code == 404

        r502 = client.get("/secure/card")
        assert r502.status_code == 502
