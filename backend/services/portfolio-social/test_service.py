"""Pytest suite for Portfolio Ledger, Guru Portfolios, Missions & API Audit Service."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Iterator

import pytest
from fastapi.testclient import TestClient

_SERVICE_DIR = Path(__file__).resolve().parent
_REPO_ROOT = _SERVICE_DIR.parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

_SPEC = importlib.util.spec_from_file_location("portfolio_social_main", _SERVICE_DIR / "main.py")
assert _SPEC and _SPEC.loader
svc = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = svc
_SPEC.loader.exec_module(svc)

from backend.shared.auth import DEMO_TOKEN, issue_token  # noqa: E402


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    db_file = tmp_path / "test_kinvest.db"
    monkeypatch.setenv("KINVEST_DB_PATH", str(db_file))
    monkeypatch.setenv("KINVEST_REQUIRE_AUTH", "false")
    monkeypatch.setenv("KINVEST_LIVE_PRICES", "false")
    svc.price_provider.clear_cache()

    with TestClient(svc.app) as test_client:
        yield test_client


def test_health(client: TestClient) -> None:
    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["service"] == "portfolio-social"
    assert body["port"] == 8008


def test_portfolio_summary_seeded_values(client: TestClient) -> None:
    resp = client.get("/secure/portfolio/summary")
    assert resp.status_code == 200
    data = resp.json()

    assert data["currency"] == "THB"
    assert data["save_thb"] == pytest.approx(125430.50, abs=0.01)
    assert data["fcd_usd"] == pytest.approx(1250.00, abs=0.01)
    assert data["fx_usd_thb"] == pytest.approx(34.05, abs=0.01)
    assert data["fcd_thb"] == pytest.approx(1250.00 * 34.05, abs=0.01)
    assert data["gold_grams"] == pytest.approx(3.25, abs=0.0001)
    assert data["gold_thb"] == pytest.approx(3.25 * 2985.00, abs=0.01)

    alloc = data["allocation"]
    assert set(alloc.keys()) == {
        "Cash (THB)",
        "Cash (USD)",
        "Gold",
        "US stocks",
        "Thai stocks",
        "Funds",
    }
    assert sum(alloc.values()) == pytest.approx(data["total_thb"], abs=0.05)
    assert sum(data["allocation_pct"].values()) == pytest.approx(100.0, abs=0.1)
    assert data["total_pnl_thb"] > 0


def test_portfolio_holdings_and_market_filter(client: TestClient) -> None:
    resp = client.get("/secure/portfolio/holdings")
    assert resp.status_code == 200
    holdings = resp.json()
    symbols = [h["symbol"] for h in holdings]
    assert symbols == ["AAPL", "NVDA", "PTT", "K-USA-A", "GOLD"]

    aapl = holdings[0]
    assert aapl["name"] == "Apple Inc."
    assert aapl["market"] == "US"
    assert aapl["currency"] == "USD"
    assert aapl["qty"] == pytest.approx(2.5)
    assert aapl["cost"] == pytest.approx(520.0)
    assert aapl["price"] == pytest.approx(231.40)
    assert aapl["value_thb"] == pytest.approx(2.5 * 231.40 * 34.05, abs=0.02)
    assert aapl["cost_thb"] == pytest.approx(520.0 * 34.05, abs=0.02)
    assert aapl["pnl_thb"] == pytest.approx(aapl["value_thb"] - aapl["cost_thb"], abs=0.02)

    us_only = client.get("/secure/portfolio/holdings", params={"market": "US"})
    assert us_only.status_code == 200
    assert {h["symbol"] for h in us_only.json()} == {"AAPL", "NVDA"}

    bad_market = client.get("/secure/portfolio/holdings", params={"market": "CRYPTO"})
    assert bad_market.status_code == 422


def test_portfolio_orders_unified_and_filtered(client: TestClient) -> None:
    resp = client.get("/secure/portfolio/orders")
    assert resp.status_code == 200
    orders = resp.json()
    assert len(orders) == 5
    assert {o["market"] for o in orders} == {"US", "TH", "FUND", "GOLD"}

    # Most recent order first (ord-seed-5 GOLD)
    assert orders[0]["symbol"] == "GOLD"

    us_orders = client.get("/secure/portfolio/orders", params={"market": "US"})
    assert us_orders.status_code == 200
    assert len(us_orders.json()) == 2
    assert all(o["market"] == "US" for o in us_orders.json())

    limited = client.get("/secure/portfolio/orders", params={"limit": 2})
    assert limited.status_code == 200
    assert len(limited.json()) == 2

    bad_limit = client.get("/secure/portfolio/orders", params={"limit": 0})
    assert bad_limit.status_code == 422

    bad_market = client.get("/secure/portfolio/orders", params={"market": "FX"})
    assert bad_market.status_code == 422


def test_social_gurus_list_and_follow_toggle(client: TestClient) -> None:
    resp = client.get("/secure/social/gurus")
    assert resp.status_code == 200
    gurus = resp.json()
    assert len(gurus) == 3
    g1 = next(g for g in gurus if g["id"] == "g1")
    assert g1["owner"] == "Dr. Niwes"
    assert g1["title"] == "Dividend Kings"
    assert g1["ytd"] == pytest.approx(14.2)
    assert g1["top"] == ["PTT", "KBANK", "CPALL"]
    assert g1["followers"] == 18234
    assert g1["following"] is False

    # Follow g1
    follow_resp = client.post("/secure/social/gurus/g1/follow")
    assert follow_resp.status_code == 200
    followed = follow_resp.json()
    assert followed["following"] is True
    assert followed["followers"] == 18235

    # Unfollow g1
    unfollow_resp = client.post("/secure/social/gurus/g1/follow")
    assert unfollow_resp.status_code == 200
    unfollowed = unfollow_resp.json()
    assert unfollowed["following"] is False
    assert unfollowed["followers"] == 18234

    # Unknown guru -> 404
    missing = client.post("/secure/social/gurus/does-not-exist/follow")
    assert missing.status_code == 404
    assert "not found" in missing.json()["detail"].lower()


def test_missions_list_complete_and_claim_flow(client: TestClient) -> None:
    resp = client.get("/secure/missions")
    assert resp.status_code == 200
    data = resp.json()
    assert data["points"] == 120
    missions = {m["id"]: m for m in data["missions"]}
    assert set(missions.keys()) == {"m1", "m2", "m3", "m4"}
    assert missions["m1"]["done"] is True
    assert missions["m1"]["claimed"] is False
    assert missions["m2"]["done"] is False

    # Claiming incomplete mission m2 -> 400
    early_claim = client.post("/secure/missions/m2/claim")
    assert early_claim.status_code == 400
    assert "not completed" in early_claim.json()["detail"].lower()

    # Complete m2 then claim
    comp = client.post("/secure/missions/m2/complete")
    assert comp.status_code == 200
    assert comp.json()["done"] is True
    assert comp.json()["claimed"] is False

    # Completing again is idempotent
    comp_again = client.post("/secure/missions/m2/complete")
    assert comp_again.status_code == 200
    assert comp_again.json()["done"] is True

    claim_m2 = client.post("/secure/missions/m2/claim")
    assert claim_m2.status_code == 200
    claimed_body = claim_m2.json()
    assert claimed_body["reward_claimed"] == 100
    assert claimed_body["points"] == 220
    assert claimed_body["mission"]["claimed"] is True

    # Double claim -> 400
    dup_claim = client.post("/secure/missions/m2/claim")
    assert dup_claim.status_code == 400
    assert "already claimed" in dup_claim.json()["detail"].lower()

    # Claim already-done seeded mission m1 (+50 -> 270)
    claim_m1 = client.post("/secure/missions/m1/claim")
    assert claim_m1.status_code == 200
    assert claim_m1.json()["points"] == 270

    # Verify persistence via GET /secure/missions
    after = client.get("/secure/missions").json()
    assert after["points"] == 270

    # Unknown mission -> 404
    assert client.post("/secure/missions/m999/complete").status_code == 404
    assert client.post("/secure/missions/m999/claim").status_code == 404


def test_audit_logs_records_requests_and_filters(client: TestClient) -> None:
    # Trigger a couple of endpoints
    assert client.get("/secure/social/gurus").status_code == 200
    assert client.get("/secure/missions").status_code == 200

    resp = client.get("/secure/audit/logs", params={"limit": 10})
    assert resp.status_code == 200
    logs = resp.json()
    assert len(logs) >= 5  # 3 seeded + 2 triggered above

    paths = [entry["path"] for entry in logs]
    assert "/secure/missions" in paths
    assert "/secure/social/gurus" in paths

    # Filter by service
    svc_logs = client.get("/secure/audit/logs", params={"service": "portfolio-social", "limit": 10})
    assert svc_logs.status_code == 200
    assert all(entry["service"] == "portfolio-social" for entry in svc_logs.json())

    # Validation on limit
    assert client.get("/secure/audit/logs", params={"limit": 500}).status_code == 422


def test_auth_enforcement_when_enabled(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("KINVEST_REQUIRE_AUTH", "true")

    # Missing header -> 401
    assert client.get("/secure/portfolio/summary").status_code == 401

    # Invalid token -> 401
    assert (
        client.get("/secure/portfolio/summary", headers={"Authorization": "Bearer bad-token"}).status_code
        == 401
    )

    # Demo token -> 200
    assert (
        client.get("/secure/portfolio/summary", headers={"Authorization": f"Bearer {DEMO_TOKEN}"}).status_code
        == 200
    )

    # Issued HMAC token -> 200
    token = issue_token()
    assert (
        client.get("/secure/missions", headers={"Authorization": f"Bearer {token}"}).status_code
        == 200
    )


def test_live_price_provider_cache_and_fallback(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("KINVEST_LIVE_PRICES", "true")
    svc.price_provider.clear_cache()

    calls = {"count": 0}

    def fake_fetch(yahoo_symbol: str) -> float | None:
        calls["count"] += 1
        if yahoo_symbol == "AAPL":
            return 250.00
        # Simulate timeout/failure for everything else -> should fall back cleanly
        return None

    monkeypatch.setattr(svc.price_provider, "_fetch_yahoo_price", fake_fetch)

    resp1 = client.get("/secure/portfolio/holdings", params={"market": "US"})
    assert resp1.status_code == 200
    aapl1 = next(h for h in resp1.json() if h["symbol"] == "AAPL")
    nvda1 = next(h for h in resp1.json() if h["symbol"] == "NVDA")
    assert aapl1["price"] == pytest.approx(250.00)
    assert nvda1["price"] == pytest.approx(142.85)  # deterministic fallback

    first_call_count = calls["count"]
    assert first_call_count > 0

    # Second call should hit TTL cache and make 0 additional live calls
    resp2 = client.get("/secure/portfolio/holdings", params={"market": "US"})
    assert resp2.status_code == 200
    assert calls["count"] == first_call_count
