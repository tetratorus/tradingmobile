"""Comprehensive pytest suite for the Digital Gold 99.99% Trading Service."""

from __future__ import annotations

import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

import pytest
from fastapi.testclient import TestClient

from backend.services.gold import main as gold_main
from backend.shared import DEMO_TOKEN, DEMO_USER_ID, db_session


@pytest.fixture()
def client(tmp_path, monkeypatch):
    """Isolated TestClient with fresh SQLite DB and offline deterministic fallback."""
    db_file = tmp_path / "gold_test.db"
    monkeypatch.setenv("KINVEST_DB_PATH", str(db_file))
    monkeypatch.setenv("KINVEST_GOLD_LIVE", "false")
    monkeypatch.setenv("KINVEST_REQUIRE_AUTH", "false")
    gold_main.clear_market_cache()
    gold_main._seeded_db_paths.clear()

    with TestClient(gold_main.app) as test_client:
        yield test_client

    gold_main.clear_market_cache()


def test_health(client: TestClient):
    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["service"] == "gold"
    assert body["port"] == 8006


def test_public_gold_price_seeded_fallback(client: TestClient):
    resp = client.get("/public/gold/price")
    assert resp.status_code == 200
    data = resp.json()
    assert data["symbol"] == "GOLD"
    assert data["name"] == "Gold 99.99% (per gram)"
    assert data["price_thb_per_gram"] == pytest.approx(2985.00, abs=0.01)
    assert data["buy_price"] > data["price_thb_per_gram"] > data["sell_price"]
    assert data["prev_close"] == pytest.approx(2972.50, abs=0.01)
    assert data["source"] == "seed_fallback"
    assert data["spot_usd_oz"] > 0
    assert data["usd_thb"] > 0
    assert data["updated_at"]


def test_public_gold_price_live_yahoo_and_caching(client: TestClient, monkeypatch):
    monkeypatch.setenv("KINVEST_GOLD_LIVE", "true")
    gold_main.clear_market_cache()

    calls: list[str] = []

    def fake_fetch(symbol: str, yf_range: str, yf_interval: str):
        calls.append(symbol)
        if symbol == "GC=F":
            return {"meta": {"regularMarketPrice": 2800.0, "chartPreviousClose": 2750.0}}
        if symbol == "THB=X":
            return {"meta": {"regularMarketPrice": 34.50, "chartPreviousClose": 34.40}}
        return None

    monkeypatch.setattr(gold_main, "_fetch_yahoo_chart", fake_fetch)

    resp1 = client.get("/public/gold/price")
    assert resp1.status_code == 200
    d1 = resp1.json()
    expected_mid = round((2800.0 * 34.50) / gold_main.TROY_OUNCE_GRAMS, 2)
    assert d1["source"] == "yahoo_finance"
    assert d1["price_thb_per_gram"] == pytest.approx(expected_mid, abs=0.01)
    assert d1["spot_usd_oz"] == 2800.0
    assert d1["usd_thb"] == 34.5
    assert calls == ["GC=F", "THB=X"]

    # Second call should be served from in-memory TTL cache without re-fetching.
    resp2 = client.get("/public/gold/price")
    assert resp2.status_code == 200
    assert resp2.json()["price_thb_per_gram"] == d1["price_thb_per_gram"]
    assert calls == ["GC=F", "THB=X"]


@pytest.mark.parametrize("range_key", ["1D", "1W", "1M", "3M", "1Y", "ALL"])
def test_public_gold_candles_all_ranges_fallback(client: TestClient, range_key: str):
    resp = client.get(f"/public/gold/candles?range={range_key}")
    assert resp.status_code == 200
    candles = resp.json()
    assert len(candles) >= 20

    prev_ts = 0
    for c in candles:
        assert c["ts"] > prev_ts
        prev_ts = c["ts"]
        assert c["low"] <= min(c["open"], c["close"]) <= max(c["open"], c["close"]) <= c["high"]
        assert c["low"] > 0

    assert candles[-1]["close"] == pytest.approx(2985.00, abs=0.05)


def test_public_gold_candles_live_yahoo(client: TestClient, monkeypatch):
    monkeypatch.setenv("KINVEST_GOLD_LIVE", "true")
    gold_main.clear_market_cache()

    def fake_fetch(symbol: str, yf_range: str, yf_interval: str):
        if symbol == "THB=X":
            return {"meta": {"regularMarketPrice": 34.0, "chartPreviousClose": 34.0}}
        if symbol == "GC=F":
            return {
                "meta": {"regularMarketPrice": 2700.0, "chartPreviousClose": 2690.0},
                "timestamp": [1730000000, 1730086400, 1730172800],
                "indicators": {
                    "quote": [
                        {
                            "open": [2680.0, 2690.0, 2695.0],
                            "high": [2700.0, 2705.0, 2710.0],
                            "low": [2670.0, 2685.0, 2690.0],
                            "close": [2690.0, 2695.0, 2700.0],
                            "volume": [1000, 1200, 1100],
                        }
                    ]
                },
            }
        return None

    monkeypatch.setattr(gold_main, "_fetch_yahoo_chart", fake_fetch)

    resp = client.get("/public/gold/candles?range=1W")
    assert resp.status_code == 200
    candles = resp.json()
    assert len(candles) == 3
    expected_close = round(2700.0 * 34.0 / gold_main.TROY_OUNCE_GRAMS, 2)
    assert candles[-1]["close"] == pytest.approx(expected_close, abs=0.02)


def test_public_gold_candles_invalid_range(client: TestClient):
    resp = client.get("/public/gold/candles?range=10Y")
    assert resp.status_code == 422


def test_secure_gold_holding_seeded_and_auth_enforcement(client: TestClient, monkeypatch):
    resp = client.get("/secure/gold/holding")
    assert resp.status_code == 200
    body = resp.json()
    assert body["symbol"] == "GOLD"
    assert body["grams"] == pytest.approx(3.25, abs=1e-6)
    assert body["cost_thb"] == pytest.approx(9701.25, abs=0.01)
    assert body["price_thb_per_gram"] == pytest.approx(2985.00, abs=0.01)
    assert body["value_thb"] == pytest.approx(9701.25, abs=0.01)
    assert body["save_balance_thb"] == pytest.approx(125430.50, abs=0.01)

    # Enforce Bearer auth when KINVEST_REQUIRE_AUTH=true.
    monkeypatch.setenv("KINVEST_REQUIRE_AUTH", "true")
    unauth = client.get("/secure/gold/holding")
    assert unauth.status_code == 401

    authed = client.get(
        "/secure/gold/holding",
        headers={"Authorization": f"Bearer {DEMO_TOKEN}"},
    )
    assert authed.status_code == 200
    assert authed.json()["grams"] == pytest.approx(3.25, abs=1e-6)


def test_buy_and_sell_gold_by_thb_and_grams(client: TestClient):
    # Initial seeded trades should exist (total 3.25 g).
    trades_init = client.get("/secure/gold/trades").json()
    assert len(trades_init) == 2

    # 1. Buy 3,000 THB worth of gold.
    buy_resp = client.post(
        "/secure/gold/trade",
        json={"side": "BUY", "amount_thb": 3000.0},
    )
    assert buy_resp.status_code == 200
    buy_data = buy_resp.json()
    assert buy_data["side"] == "BUY"
    assert buy_data["amount_thb"] == pytest.approx(3000.0, abs=0.01)
    assert buy_data["grams"] > 1.0
    assert buy_data["holding_grams"] == pytest.approx(3.25 + buy_data["grams"], abs=1e-5)
    assert buy_data["save_balance_thb"] == pytest.approx(125430.50 - 3000.0, abs=0.01)

    # Verify mission m4 ("Buy gold") was marked done.
    with db_session() as conn:
        m4 = conn.execute(
            "SELECT done FROM missions WHERE id = 'm4' AND user_id = ?",
            (DEMO_USER_ID,),
        ).fetchone()
        assert m4 is not None and m4["done"] == 1

    # 2. Buy 0.5 grams of gold.
    buy_grams_resp = client.post(
        "/secure/gold/trade",
        json={"side": "BUY", "grams": 0.5},
    )
    assert buy_grams_resp.status_code == 200
    bg_data = buy_grams_resp.json()
    assert bg_data["grams"] == pytest.approx(0.5, abs=1e-6)
    assert bg_data["holding_grams"] == pytest.approx(buy_data["holding_grams"] + 0.5, abs=1e-5)

    # 3. Sell 1.0 gram of gold.
    sell_resp = client.post(
        "/secure/gold/trade",
        json={"side": "SELL", "grams": 1.0},
    )
    assert sell_resp.status_code == 200
    sell_data = sell_resp.json()
    assert sell_data["side"] == "SELL"
    assert sell_data["grams"] == pytest.approx(1.0, abs=1e-6)
    assert sell_data["holding_grams"] == pytest.approx(bg_data["holding_grams"] - 1.0, abs=1e-5)
    assert sell_data["save_balance_thb"] == pytest.approx(
        bg_data["save_balance_thb"] + sell_data["amount_thb"], abs=0.01
    )

    # 4. Trade history now includes all 5 records (2 seeded + 3 new).
    trades_after = client.get("/secure/gold/trades").json()
    assert len(trades_after) == 5
    assert trades_after[0]["id"] == sell_data["id"]


def test_gold_trade_validation_errors(client: TestClient):
    # Neither amount_thb nor grams
    r1 = client.post("/secure/gold/trade", json={"side": "BUY"})
    assert r1.status_code == 400

    # Both amount_thb and grams
    r2 = client.post("/secure/gold/trade", json={"side": "BUY", "amount_thb": 500, "grams": 0.2})
    assert r2.status_code == 400

    # Below 100 THB minimum (by THB)
    r3 = client.post("/secure/gold/trade", json={"side": "BUY", "amount_thb": 50.0})
    assert r3.status_code == 400
    assert "100 THB" in r3.json()["detail"]

    # Below 100 THB minimum (by grams)
    r4 = client.post("/secure/gold/trade", json={"side": "BUY", "grams": 0.01})
    assert r4.status_code == 400
    assert "100 THB" in r4.json()["detail"]

    # Non-positive amount
    r5 = client.post("/secure/gold/trade", json={"side": "BUY", "amount_thb": -100})
    assert r5.status_code == 400

    # Insufficient K Save THB balance
    r6 = client.post("/secure/gold/trade", json={"side": "BUY", "amount_thb": 999999.0})
    assert r6.status_code == 400
    assert "Insufficient THB" in r6.json()["detail"]

    # Insufficient gold holding on SELL
    r7 = client.post("/secure/gold/trade", json={"side": "SELL", "grams": 100.0})
    assert r7.status_code == 400
    assert "Insufficient gold" in r7.json()["detail"]


def test_physical_gold_redemption_happy_path_and_errors(client: TestClient):
    # Seeded redemption exists.
    initial = client.get("/secure/gold/redemptions").json()
    assert len(initial) == 1
    assert initial[0]["partner"] == "MTS"
    assert initial[0]["status"] == "COMPLETED"

    # Redeem 1.25 g at YLG Sathorn HQ.
    r_ok = client.post(
        "/secure/gold/redeem",
        json={"grams": 1.25, "partner": "YLG", "branch": "Sathorn HQ"},
    )
    assert r_ok.status_code == 200
    body = r_ok.json()
    assert body["partner"] == "YLG"
    assert body["branch"] == "Sathorn HQ"
    assert body["status"] == "PENDING"
    assert body["ref_code"].startswith("RDM-YLG-")
    assert body["remaining_grams"] == pytest.approx(2.0, abs=1e-6)

    # Holding reflects reduced gold balance.
    holding = client.get("/secure/gold/holding").json()
    assert holding["grams"] == pytest.approx(2.0, abs=1e-6)

    # Redemptions list includes the new request first.
    redemptions = client.get("/secure/gold/redemptions").json()
    assert len(redemptions) == 2
    assert redemptions[0]["id"] == body["id"]

    # Insufficient gold holding for redemption -> 400.
    r_too_much = client.post(
        "/secure/gold/redeem",
        json={"grams": 5.0, "partner": "MTS", "branch": "CentralWorld"},
    )
    assert r_too_much.status_code == 400
    assert "Insufficient gold" in r_too_much.json()["detail"]

    # Invalid partner -> 422.
    r_bad_partner = client.post(
        "/secure/gold/redeem",
        json={"grams": 1.0, "partner": "UNKNOWN", "branch": "Siam"},
    )
    assert r_bad_partner.status_code == 422

    # Non-positive grams -> 422.
    r_zero = client.post(
        "/secure/gold/redeem",
        json={"grams": 0, "partner": "MTS", "branch": "CentralWorld"},
    )
    assert r_zero.status_code == 422

    # Blank branch -> 422.
    r_blank_branch = client.post(
        "/secure/gold/redeem",
        json={"grams": 0.5, "partner": "MTS", "branch": "   "},
    )
    assert r_blank_branch.status_code == 422
