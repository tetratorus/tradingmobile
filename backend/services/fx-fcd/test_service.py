"""Comprehensive pytest suite for the Multi-Currency FX & FCD Wallet Service."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Any, Dict

import httpx
import pytest
from fastapi.testclient import TestClient

_SERVICE_DIR = Path(__file__).resolve().parent
_REPO_ROOT = _SERVICE_DIR.parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

_SPEC = importlib.util.spec_from_file_location("fx_fcd_main", _SERVICE_DIR / "main.py")
assert _SPEC is not None and _SPEC.loader is not None
fx_main = importlib.util.module_from_spec(_SPEC)
sys.modules["fx_fcd_main"] = fx_main
_SPEC.loader.exec_module(fx_main)

from backend.shared.auth import DEMO_TOKEN, issue_token  # noqa: E402
from backend.shared.db import db_session  # noqa: E402


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    db_file = tmp_path / "kinvest_fx_test.db"
    monkeypatch.setenv("KINVEST_DB_PATH", str(db_file))
    monkeypatch.setenv("KINVEST_FX_DISABLE_LIVE", "true")
    monkeypatch.setenv("KINVEST_REQUIRE_AUTH", "false")
    fx_main.clear_caches()
    with TestClient(fx_main.app) as c:
        yield c
    fx_main.clear_caches()


# ---------------------------------------------------------------------------
# Health & Public FX Rates
# ---------------------------------------------------------------------------


def test_health(client: TestClient) -> None:
    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["service"] == "fx-fcd"
    assert body["port"] == 8003


def test_public_fx_rates_seeded_fallback(client: TestClient) -> None:
    resp = client.get("/public/fx/rates")
    assert resp.status_code == 200
    data = resp.json()
    assert data["base"] == "THB"
    rates = {r["currency"]: r for r in data["rates"]}
    assert set(rates.keys()) == {"USD", "JPY", "EUR", "GBP", "SGD"}

    usd = rates["USD"]
    assert usd["pair"] == "USDTHB"
    assert usd["buy_thb"] == 34.25
    assert usd["sell_thb"] == 34.05
    assert usd["mid_thb"] == 34.15
    assert usd["spread_thb"] == pytest.approx(0.20, abs=1e-4)
    assert usd["spread_bps"] > 0
    assert usd["source"] == "seeded_fallback"
    assert usd["updated_at"]

    for ccy, rate in rates.items():
        assert rate["buy_thb"] > rate["mid_thb"] > rate["sell_thb"] > 0, ccy


def test_public_fx_single_rate_and_invalid_currency(client: TestClient) -> None:
    ok = client.get("/public/fx/rates/eur")
    assert ok.status_code == 200
    assert ok.json()["currency"] == "EUR"
    assert ok.json()["pair"] == "EURTHB"

    bad = client.get("/public/fx/rates/BTC")
    assert bad.status_code == 400
    assert "Unsupported currency" in bad.json()["detail"]


def test_live_yahoo_finance_rate_and_ttl_cache(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("KINVEST_FX_DISABLE_LIVE", "false")
    fx_main.clear_caches()

    calls = {"count": 0}

    class _FakeResp:
        def raise_for_status(self) -> None:
            return None

        def json(self) -> Dict[str, Any]:
            return {
                "chart": {
                    "result": [
                        {"meta": {"regularMarketPrice": 35.00}},
                    ]
                }
            }

    class _FakeClient:
        def __init__(self, *args, **kwargs) -> None:
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args) -> None:
            return None

        def get(self, url: str, params: dict | None = None):
            calls["count"] += 1
            return _FakeResp()

    monkeypatch.setattr(fx_main.httpx, "Client", _FakeClient)

    r1 = client.get("/public/fx/rates/USD")
    assert r1.status_code == 200
    body1 = r1.json()
    assert body1["source"] == "yahoo_finance"
    assert body1["mid_thb"] == 35.0
    assert body1["buy_thb"] > 35.0 > body1["sell_thb"]
    assert calls["count"] == 1

    # Second call should be served from TTL cache without hitting Yahoo again.
    r2 = client.get("/public/fx/rates/USD")
    assert r2.status_code == 200
    assert r2.json()["mid_thb"] == 35.0
    assert calls["count"] == 1


def test_live_yahoo_finance_timeout_falls_back_cleanly(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("KINVEST_FX_DISABLE_LIVE", "false")
    fx_main.clear_caches()

    class _FailingClient:
        def __init__(self, *args, **kwargs) -> None:
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args) -> None:
            return None

        def get(self, url: str, params: dict | None = None):
            raise httpx.TimeoutException("timed out")

    monkeypatch.setattr(fx_main.httpx, "Client", _FailingClient)

    resp = client.get("/public/fx/rates/USD")
    assert resp.status_code == 200
    body = resp.json()
    assert body["source"] == "seeded_fallback"
    assert body["buy_thb"] == 34.25
    assert body["sell_thb"] == 34.05


def test_public_fx_cross_rates(client: TestClient) -> None:
    resp = client.get("/public/fx/cross", params={"from": "USD", "to": "JPY"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["pair"] == "USDJPY"
    assert body["buy_rate"] >= body["mid_rate"] >= body["sell_rate"] > 0
    # 34.15 / 0.2280 ~= 149.78
    assert 130.0 < body["mid_rate"] < 170.0

    inv = client.get("/public/fx/cross", params={"from": "THB", "to": "USD"})
    assert inv.status_code == 200
    assert inv.json()["pair"] == "THBUSD"
    assert inv.json()["mid_rate"] == pytest.approx(1.0 / 34.15, rel=0.01)

    same = client.get("/public/fx/cross", params={"from": "USD", "to": "USD"})
    assert same.status_code == 400

    unsupported = client.get("/public/fx/cross", params={"from": "BTC", "to": "USD"})
    assert unsupported.status_code == 400


# ---------------------------------------------------------------------------
# Public FX Quote History
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("range_key", ["1D", "1W", "1M", "3M", "1Y", "ALL"])
def test_public_fx_history_fallback_ranges(client: TestClient, range_key: str) -> None:
    resp = client.get("/public/fx/history", params={"pair": "USDTHB", "range": range_key})
    assert resp.status_code == 200
    candles = resp.json()
    assert len(candles) >= 20
    prev_ts = 0
    for c in candles:
        assert c["ts"] > prev_ts
        prev_ts = c["ts"]
        assert c["low"] <= min(c["open"], c["close"])
        assert c["high"] >= max(c["open"], c["close"])
        assert c["low"] > 0


def test_public_fx_history_cross_pair_and_validation(client: TestClient) -> None:
    cross = client.get("/public/fx/history", params={"pair": "EURUSD", "range": "1M"})
    assert cross.status_code == 200
    assert len(cross.json()) >= 20

    short_code = client.get("/public/fx/history", params={"pair": "JPY", "range": "1W"})
    assert short_code.status_code == 200
    assert len(short_code.json()) >= 20

    bad_pair = client.get("/public/fx/history", params={"pair": "INVALID"})
    assert bad_pair.status_code == 400

    bad_range = client.get("/public/fx/history", params={"pair": "USDTHB", "range": "10Y"})
    assert bad_range.status_code == 422


def test_public_fx_history_live_yahoo_parsing(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("KINVEST_FX_DISABLE_LIVE", "false")
    fx_main.clear_caches()

    class _FakeHistoryResp:
        def raise_for_status(self) -> None:
            return None

        def json(self) -> Dict[str, Any]:
            return {
                "chart": {
                    "result": [
                        {
                            "timestamp": [1700000000, 1700086400],
                            "indicators": {
                                "quote": [
                                    {
                                        "open": [34.10, 34.20],
                                        "high": [34.30, 34.40],
                                        "low": [34.00, 34.15],
                                        "close": [34.20, 34.35],
                                        "volume": [None, None],
                                    }
                                ]
                            },
                        }
                    ]
                }
            }

    class _FakeHistoryClient:
        def __init__(self, *args, **kwargs) -> None:
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args) -> None:
            return None

        def get(self, url: str, params: dict | None = None):
            return _FakeHistoryResp()

    monkeypatch.setattr(fx_main.httpx, "Client", _FakeHistoryClient)

    resp = client.get("/public/fx/history", params={"pair": "USDTHB", "range": "1M"})
    assert resp.status_code == 200
    candles = resp.json()
    assert len(candles) == 2
    assert candles[0]["ts"] == 1700000000
    assert candles[1]["close"] == 34.35


# ---------------------------------------------------------------------------
# Secure FCD Wallets, Quotes, Orders & Ledger
# ---------------------------------------------------------------------------


def test_fcd_wallets_seeded_balances(client: TestClient) -> None:
    resp = client.get("/secure/fcd/wallets")
    assert resp.status_code == 200
    data = resp.json()
    assert data["save_thb_balance"] == pytest.approx(125430.50)

    wallets = {w["currency"]: w for w in data["wallets"]}
    assert list(wallets.keys()) == ["USD", "JPY", "EUR", "GBP", "SGD"]
    assert wallets["USD"]["balance"] == pytest.approx(1250.00)
    assert wallets["USD"]["account_no"] == "800-1-23456-7"
    assert wallets["USD"]["value_thb"] == pytest.approx(1250.00 * 34.05, abs=0.01)
    for ccy in ("JPY", "EUR", "GBP", "SGD"):
        assert wallets[ccy]["balance"] == 0.0
        assert wallets[ccy]["value_thb"] == 0.0

    single = client.get("/secure/fcd/wallets/USD")
    assert single.status_code == 200
    assert single.json()["balance"] == pytest.approx(1250.00)

    missing = client.get("/secure/fcd/wallets/AUD")
    assert missing.status_code == 404


def test_fx_quote_transparent_spread(client: TestClient) -> None:
    buy_q = client.post("/secure/fx/quote", json={"currency": "USD", "side": "BUY", "amount": 100})
    assert buy_q.status_code == 200
    b = buy_q.json()
    assert b["rate_thb"] == 34.25
    assert b["mid_thb"] == 34.15
    assert b["spread_thb"] == pytest.approx(0.20, abs=1e-4)
    assert b["thb_amount"] == pytest.approx(3425.00)
    assert b["spread_cost_thb"] == pytest.approx(10.00)

    sell_q = client.post("/secure/fx/quote", json={"currency": "USD", "side": "SELL", "amount": 100})
    assert sell_q.status_code == 200
    s = sell_q.json()
    assert s["rate_thb"] == 34.05
    assert s["thb_amount"] == pytest.approx(3405.00)
    assert s["spread_cost_thb"] == pytest.approx(10.00)


def test_fx_order_buy_and_sell_roundtrip(client: TestClient) -> None:
    # Buy 100 USD @ 34.25 = 3,425.00 THB
    buy_resp = client.post(
        "/secure/fx/order",
        json={"currency": "USD", "side": "BUY", "amount": 100.0},
    )
    assert buy_resp.status_code == 200
    buy_data = buy_resp.json()
    assert buy_data["status"] == "FILLED"
    assert buy_data["rate_thb"] == 34.25
    assert buy_data["thb_amount"] == pytest.approx(3425.00)
    assert buy_data["fcd_balance"] == pytest.approx(1350.00)
    assert buy_data["save_thb_balance"] == pytest.approx(125430.50 - 3425.00)

    # Buy 10,000 JPY @ 0.2295 = 2,295.00 THB
    jpy_resp = client.post(
        "/secure/fx/order",
        json={"currency": "jpy", "side": "buy", "amount": 10000},
    )
    assert jpy_resp.status_code == 200
    assert jpy_resp.json()["currency"] == "JPY"
    assert jpy_resp.json()["fcd_balance"] == pytest.approx(10000.0)

    # Sell 50 USD @ 34.05 = 1,702.50 THB
    sell_resp = client.post(
        "/secure/fx/order",
        json={"currency": "USD", "side": "SELL", "amount": 50.0},
    )
    assert sell_resp.status_code == 200
    sell_data = sell_resp.json()
    assert sell_data["rate_thb"] == 34.05
    assert sell_data["thb_amount"] == pytest.approx(1702.50)
    assert sell_data["fcd_balance"] == pytest.approx(1300.00)

    # Verify shared transactions table also recorded the FCD FX transactions
    with db_session() as conn:
        txns = conn.execute(
            "SELECT title, account, category, amount, currency FROM transactions WHERE category = 'FX'"
        ).fetchall()
    assert len(txns) == 3
    assert all(t["account"] == "FCD" for t in txns)

    # Verify ledger has 2 seeded + 3 new entries
    ledger = client.get("/secure/fx/ledger")
    assert ledger.status_code == 200
    ldata = ledger.json()
    assert ldata["total"] == 5
    assert len(ldata["items"]) == 5
    assert ldata["items"][0]["side"] == "SELL"
    assert ldata["items"][0]["currency"] == "USD"


def test_fx_order_validation_and_insufficient_balance(client: TestClient) -> None:
    # Insufficient THB for huge USD buy
    too_much_thb = client.post(
        "/secure/fx/order",
        json={"currency": "USD", "side": "BUY", "amount": 100000.0},
    )
    assert too_much_thb.status_code == 400
    assert "Insufficient THB balance" in too_much_thb.json()["detail"]

    # Insufficient EUR for sell (seeded balance is 0)
    no_eur = client.post(
        "/secure/fx/order",
        json={"currency": "EUR", "side": "SELL", "amount": 10.0},
    )
    assert no_eur.status_code == 400
    assert "Insufficient EUR balance" in no_eur.json()["detail"]

    # Non-positive amount
    zero_amt = client.post(
        "/secure/fx/order",
        json={"currency": "USD", "side": "BUY", "amount": 0},
    )
    assert zero_amt.status_code == 422

    # Unsupported currency
    bad_ccy = client.post(
        "/secure/fx/order",
        json={"currency": "KRW", "side": "BUY", "amount": 100},
    )
    assert bad_ccy.status_code == 422

    # Invalid side
    bad_side = client.post(
        "/secure/fx/order",
        json={"currency": "USD", "side": "HOLD", "amount": 100},
    )
    assert bad_side.status_code == 422


def test_fx_ledger_filters_and_pagination(client: TestClient) -> None:
    # Seeded ledger has 2 USD BUY entries
    base = client.get("/secure/fx/ledger")
    assert base.status_code == 200
    assert base.json()["total"] == 2

    # Execute a EUR BUY and USD SELL
    assert client.post("/secure/fx/order", json={"currency": "EUR", "side": "BUY", "amount": 50}).status_code == 200
    assert client.post("/secure/fx/order", json={"currency": "USD", "side": "SELL", "amount": 25}).status_code == 200

    eur_only = client.get("/secure/fx/ledger", params={"currency": "EUR"})
    assert eur_only.status_code == 200
    assert eur_only.json()["total"] == 1
    assert eur_only.json()["items"][0]["currency"] == "EUR"

    sells_only = client.get("/secure/fx/ledger", params={"side": "SELL"})
    assert sells_only.status_code == 200
    assert sells_only.json()["total"] == 1
    assert sells_only.json()["items"][0]["side"] == "SELL"

    page = client.get("/secure/fx/ledger", params={"limit": 2, "offset": 1})
    assert page.status_code == 200
    assert page.json()["total"] == 4
    assert len(page.json()["items"]) == 2

    bad_filter = client.get("/secure/fx/ledger", params={"currency": "BTC"})
    assert bad_filter.status_code == 400


def test_auth_enforcement_when_required(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("KINVEST_REQUIRE_AUTH", "true")

    # Public routes still work without token
    assert client.get("/public/fx/rates").status_code == 200
    assert client.get("/public/fx/history").status_code == 200

    # Secure routes reject missing or bad token
    assert client.get("/secure/fcd/wallets").status_code == 401
    assert client.get("/secure/fx/ledger").status_code == 401
    assert (
        client.post(
            "/secure/fx/order",
            json={"currency": "USD", "side": "BUY", "amount": 10},
        ).status_code
        == 401
    )

    # Demo token succeeds
    demo_hdr = {"Authorization": f"Bearer {DEMO_TOKEN}"}
    assert client.get("/secure/fcd/wallets", headers=demo_hdr).status_code == 200

    # Signed token succeeds
    signed_hdr = {"Authorization": f"Bearer {issue_token()}"}
    assert client.get("/secure/fx/ledger", headers=signed_hdr).status_code == 200
