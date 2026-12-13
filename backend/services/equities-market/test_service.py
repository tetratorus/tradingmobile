"""Comprehensive pytest suite for the K+ Invest Equities & Market Data Service (port 8004)."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Any, Dict, Optional

import pytest
from fastapi.testclient import TestClient

_SERVICE_DIR = Path(__file__).resolve().parent
_REPO_ROOT = _SERVICE_DIR.parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))


def _load_service_module():
    spec = importlib.util.spec_from_file_location("equities_market_main", _SERVICE_DIR / "main.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["equities_market_main"] = module
    spec.loader.exec_module(module)
    return module


svc = _load_service_module()

from backend.shared.db import DEMO_USER_ID, db_session  # noqa: E402


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Isolated SQLite DB, cleared TTL cache, and offline mode by default for fast deterministic tests."""
    db_file = tmp_path / "equities_test.db"
    monkeypatch.setenv("KINVEST_DB_PATH", str(db_file))
    monkeypatch.setenv("KINVEST_MARKET_OFFLINE", "true")
    monkeypatch.setenv("KINVEST_REQUIRE_AUTH", "false")
    svc._CACHE.clear()
    with TestClient(svc.app) as c:
        yield c
    svc._CACHE.clear()


# -------------------- Health & Market Discovery --------------------


def test_health(client: TestClient) -> None:
    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["service"] == "equities-market"
    assert body["port"] == 8004


def test_list_assets_all_and_filtered(client: TestClient) -> None:
    resp = client.get("/public/market/assets")
    assert resp.status_code == 200
    assets = resp.json()
    assert len(assets) == 16
    symbols = {a["symbol"] for a in assets}
    assert {"AAPL", "NVDA", "TSLA", "MSFT", "VOO", "AMZN", "GOOGL", "META"} <= symbols
    assert {"KBANK", "PTT", "CPALL", "AOT", "DELTA", "ADVANC", "SCB", "BDMS"} <= symbols

    us_resp = client.get("/public/market/assets", params={"market": "US"})
    assert us_resp.status_code == 200
    us_assets = us_resp.json()
    assert len(us_assets) == 8
    assert all(a["market"] == "US" and a["currency"] == "USD" for a in us_assets)

    th_resp = client.get("/public/market/assets", params={"market": "TH"})
    assert th_resp.status_code == 200
    th_assets = th_resp.json()
    assert len(th_assets) == 8
    assert all(a["market"] == "TH" and a["currency"] == "THB" for a in th_assets)

    bad_resp = client.get("/public/market/assets", params={"market": "CRYPTO"})
    assert bad_resp.status_code == 422


def test_single_asset_quote_and_not_found(client: TestClient) -> None:
    resp = client.get("/public/market/assets/kbank")
    assert resp.status_code == 200
    data = resp.json()
    assert data["symbol"] == "KBANK"
    assert data["market"] == "TH"
    assert data["currency"] == "THB"
    assert data["price"] == 152.00
    assert data["source"] == "fallback"

    missing = client.get("/public/market/assets/UNKNOWN")
    assert missing.status_code == 404
    assert "Unknown equity symbol" in missing.json()["detail"]


def test_live_yahoo_quote_parse_and_ttl_cache(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("KINVEST_MARKET_OFFLINE", "false")
    calls = {"count": 0}

    async def fake_fetch(yahoo_symbol: str, yf_range: str, yf_interval: str) -> Optional[Dict[str, Any]]:
        calls["count"] += 1
        assert yahoo_symbol == "AAPL"
        return {
            "meta": {
                "regularMarketPrice": 240.50,
                "chartPreviousClose": 235.00,
                "regularMarketVolume": 55_000_000,
            }
        }

    monkeypatch.setattr(svc, "_fetch_yahoo_chart", fake_fetch)
    svc._CACHE.clear()

    r1 = client.get("/public/market/assets/AAPL")
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["source"] == "yahoo_finance"
    assert d1["price"] == 240.50
    assert d1["prev_close"] == 235.00
    assert d1["change_pct"] == 2.34

    # Second call should be served from in-memory TTL cache without re-fetching.
    r2 = client.get("/public/market/assets/AAPL")
    assert r2.status_code == 200
    assert r2.json()["price"] == 240.50
    assert calls["count"] == 1


# -------------------- Candles --------------------


@pytest.mark.parametrize("range_key", ["1D", "1W", "1M", "3M", "1Y", "ALL"])
def test_fallback_candles_all_ranges(client: TestClient, range_key: str) -> None:
    resp = client.get("/public/market/candles/NVDA", params={"range": range_key})
    assert resp.status_code == 200
    candles = resp.json()
    assert len(candles) >= 20
    prev_ts = 0
    for c in candles:
        assert c["ts"] > prev_ts
        prev_ts = c["ts"]
        assert c["low"] <= min(c["open"], c["close"])
        assert c["high"] >= max(c["open"], c["close"])
        assert c["open"] > 0 and c["close"] > 0
        assert c["volume"] > 0
    assert candles[-1]["close"] == svc.EQUITY_UNIVERSE["NVDA"].fallback_price


def test_live_yahoo_candles_parsing_skips_nulls(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("KINVEST_MARKET_OFFLINE", "false")

    async def fake_fetch(yahoo_symbol: str, yf_range: str, yf_interval: str) -> Optional[Dict[str, Any]]:
        assert yahoo_symbol == "PTT.BK"
        return {
            "timestamp": [1700000000, 1700086400, 1700172800],
            "indicators": {
                "quote": [
                    {
                        "open": [32.0, None, 32.5],
                        "high": [33.0, None, 33.25],
                        "low": [31.75, None, 32.25],
                        "close": [32.5, None, 33.0],
                        "volume": [1000000, None, 1500000],
                    }
                ]
            },
        }

    monkeypatch.setattr(svc, "_fetch_yahoo_chart", fake_fetch)
    svc._CACHE.clear()

    resp = client.get("/public/market/candles/PTT", params={"range": "1M"})
    assert resp.status_code == 200
    candles = resp.json()
    assert len(candles) == 2
    assert candles[0]["close"] == 32.5
    assert candles[1]["close"] == 33.0


def test_candles_validation_errors(client: TestClient) -> None:
    assert client.get("/public/market/candles/AAPL", params={"range": "10Y"}).status_code == 422
    assert client.get("/public/market/candles/FAKE", params={"range": "1D"}).status_code == 404


# -------------------- Trending, News & Banners --------------------


def test_trending_movers_sorted_by_abs_change(client: TestClient) -> None:
    resp = client.get("/public/market/trending", params={"limit": 6})
    assert resp.status_code == 200
    items = resp.json()
    assert len(items) == 6
    abs_changes = [abs(x["change_pct"]) for x in items]
    assert abs_changes == sorted(abs_changes, reverse=True)


def test_news_and_banners(client: TestClient) -> None:
    news_resp = client.get("/public/market/news", params={"limit": 5})
    assert news_resp.status_code == 200
    news = news_resp.json()
    assert len(news) == 5
    assert all({"id", "symbol", "title", "source", "published_at"} <= set(n.keys()) for n in news)

    sym_news = client.get("/public/market/news", params={"symbol": "kbank"})
    assert sym_news.status_code == 200
    assert len(sym_news.json()) >= 1
    assert all(n["symbol"] == "KBANK" for n in sym_news.json())

    banners_resp = client.get("/public/market/banners")
    assert banners_resp.status_code == 200
    titles = [b["title"] for b in banners_resp.json()]
    assert "US stocks from 50 THB" in titles


# -------------------- US Fractional Orders --------------------


def test_us_market_buy_and_sell_flow(client: TestClient) -> None:
    # Seeded FCD USD is 1,250.00; seeded AAPL holding is 2.5 shares.
    buy_resp = client.post(
        "/secure/stock-order/us",
        json={"symbol": "AAPL", "side": "BUY", "order_type": "MARKET", "amount_usd": 100.0},
    )
    assert buy_resp.status_code == 200
    order = buy_resp.json()
    assert order["symbol"] == "AAPL"
    assert order["market"] == "US"
    assert order["currency"] == "USD"
    assert order["status"] == "FILLED"
    assert order["amount"] == 100.0
    assert order["qty"] == pytest.approx(100.0 / 231.40, rel=1e-4)

    with db_session() as conn:
        usd_bal = conn.execute(
            "SELECT balance FROM wallets WHERE user_id = ? AND account_type = 'FCD' AND currency = 'USD'",
            (DEMO_USER_ID,),
        ).fetchone()["balance"]
        assert usd_bal == pytest.approx(1150.0, abs=0.01)

        m2_done = conn.execute(
            "SELECT done FROM missions WHERE user_id = ? AND id = 'm2'", (DEMO_USER_ID,)
        ).fetchone()["done"]
        assert m2_done == 1

    sell_resp = client.post(
        "/secure/stock-order/us",
        json={"symbol": "AAPL", "side": "SELL", "order_type": "MARKET", "amount_usd": 50.0},
    )
    assert sell_resp.status_code == 200
    assert sell_resp.json()["status"] == "FILLED"

    with db_session() as conn:
        usd_bal = conn.execute(
            "SELECT balance FROM wallets WHERE user_id = ? AND account_type = 'FCD' AND currency = 'USD'",
            (DEMO_USER_ID,),
        ).fetchone()["balance"]
        assert usd_bal == pytest.approx(1200.0, abs=0.01)


def test_us_limit_orders_open_and_marketable(client: TestClient) -> None:
    # AAPL fallback price is 231.40 -> limit BUY at 200.00 rests OPEN.
    open_resp = client.post(
        "/secure/stock-order/us",
        json={
            "symbol": "AAPL",
            "side": "BUY",
            "order_type": "LIMIT",
            "amount_usd": 100.0,
            "limit_price": 200.0,
        },
    )
    assert open_resp.status_code == 200
    assert open_resp.json()["status"] == "OPEN"
    assert open_resp.json()["price"] == 200.0

    # Limit BUY at 250.00 is marketable -> fills immediately.
    fill_resp = client.post(
        "/secure/stock-order/us",
        json={
            "symbol": "AAPL",
            "side": "BUY",
            "order_type": "LIMIT",
            "amount_usd": 100.0,
            "limit_price": 250.0,
        },
    )
    assert fill_resp.status_code == 200
    assert fill_resp.json()["status"] == "FILLED"


def test_us_order_validation_errors(client: TestClient) -> None:
    # Below 1.50 USD minimum
    r_min = client.post(
        "/secure/stock-order/us",
        json={"symbol": "AAPL", "side": "BUY", "amount_usd": 1.00},
    )
    assert r_min.status_code == 400
    assert "1.50 USD" in r_min.json()["detail"]

    # Thai symbol submitted to US endpoint
    r_mkt = client.post(
        "/secure/stock-order/us",
        json={"symbol": "KBANK", "side": "BUY", "amount_usd": 50.0},
    )
    assert r_mkt.status_code == 400
    assert "/secure/stock-order/th" in r_mkt.json()["detail"]

    # LIMIT order missing limit_price
    r_lim = client.post(
        "/secure/stock-order/us",
        json={"symbol": "NVDA", "side": "BUY", "order_type": "LIMIT", "amount_usd": 50.0},
    )
    assert r_lim.status_code == 400

    # Insufficient USD balance (seeded 1,250.00 USD)
    r_bal = client.post(
        "/secure/stock-order/us",
        json={"symbol": "NVDA", "side": "BUY", "amount_usd": 5000.0},
    )
    assert r_bal.status_code == 400
    assert "Insufficient USD" in r_bal.json()["detail"]

    # Insufficient shares to sell (META is not held)
    r_sell = client.post(
        "/secure/stock-order/us",
        json={"symbol": "META", "side": "SELL", "amount_usd": 100.0},
    )
    assert r_sell.status_code == 400
    assert "Not enough META shares" in r_sell.json()["detail"]


# -------------------- Thai SET Board-Lot Orders --------------------


@pytest.mark.parametrize("bad_qty", [0, -100, 1, 50, 99, 101, 150, 250])
def test_th_strict_board_lot_validation(client: TestClient, bad_qty: int) -> None:
    resp = client.post(
        "/secure/stock-order/th",
        json={"symbol": "KBANK", "side": "BUY", "qty": bad_qty},
    )
    assert resp.status_code == 400
    assert "board lots of 100" in resp.json()["detail"]


def test_th_market_buy_sell_and_limit_flow(client: TestClient) -> None:
    # Seeded K Save THB is 125,430.50; KBANK fallback price is 152.00 -> 100 shares = 15,200 THB.
    buy_resp = client.post(
        "/secure/stock-order/th",
        json={"symbol": "KBANK", "side": "BUY", "order_type": "MARKET", "qty": 100},
    )
    assert buy_resp.status_code == 200
    order = buy_resp.json()
    assert order["symbol"] == "KBANK"
    assert order["market"] == "TH"
    assert order["currency"] == "THB"
    assert order["qty"] == 100.0
    assert order["amount"] == 15200.0
    assert order["status"] == "FILLED"

    # Seeded PTT holding is 300 shares -> sell 100 shares.
    sell_resp = client.post(
        "/secure/stock-order/th",
        json={"symbol": "PTT", "side": "SELL", "order_type": "MARKET", "qty": 100},
    )
    assert sell_resp.status_code == 200
    assert sell_resp.json()["amount"] == 3275.0

    # Non-marketable limit SELL on PTT above 32.75 rests OPEN.
    lim_resp = client.post(
        "/secure/stock-order/th",
        json={
            "symbol": "PTT",
            "side": "SELL",
            "order_type": "LIMIT",
            "qty": 100,
            "limit_price": 40.0,
        },
    )
    assert lim_resp.status_code == 200
    assert lim_resp.json()["status"] == "OPEN"

    with db_session() as conn:
        ptt_qty = conn.execute(
            "SELECT qty FROM holdings WHERE user_id = ? AND symbol = 'PTT'", (DEMO_USER_ID,)
        ).fetchone()["qty"]
        assert ptt_qty == 200.0


def test_th_order_validation_errors(client: TestClient) -> None:
    # US symbol on TH endpoint
    r_mkt = client.post(
        "/secure/stock-order/th",
        json={"symbol": "AAPL", "side": "BUY", "qty": 100},
    )
    assert r_mkt.status_code == 400
    assert "/secure/stock-order/us" in r_mkt.json()["detail"]

    # Insufficient THB balance (1000 * 284 = 284,000 > 125,430.50)
    r_bal = client.post(
        "/secure/stock-order/th",
        json={"symbol": "ADVANC", "side": "BUY", "qty": 1000},
    )
    assert r_bal.status_code == 400
    assert "Insufficient THB" in r_bal.json()["detail"]

    # Insufficient shares to sell (seeded PTT has 300)
    r_sell = client.post(
        "/secure/stock-order/th",
        json={"symbol": "PTT", "side": "SELL", "qty": 400},
    )
    assert r_sell.status_code == 400
    assert "Not enough PTT shares" in r_sell.json()["detail"]


def test_list_stock_orders_filters(client: TestClient) -> None:
    client.post(
        "/secure/stock-order/us",
        json={"symbol": "NVDA", "side": "BUY", "amount_usd": 25.0},
    )
    client.post(
        "/secure/stock-order/th",
        json={"symbol": "PTT", "side": "BUY", "qty": 100},
    )

    all_orders = client.get("/secure/stock-order/orders").json()
    assert len(all_orders) == 2

    us_only = client.get("/secure/stock-order/orders", params={"market": "US"}).json()
    assert len(us_only) == 1
    assert us_only[0]["symbol"] == "NVDA"

    ptt_only = client.get("/secure/stock-order/orders", params={"symbol": "ptt"}).json()
    assert len(ptt_only) == 1
    assert ptt_only[0]["symbol"] == "PTT"


# -------------------- Watchlist & Auth --------------------


def test_watchlist_crud(client: TestClient) -> None:
    seeded = client.get("/secure/watchlist")
    assert seeded.status_code == 200
    seeded_syms = [a["symbol"] for a in seeded.json()]
    assert set(seeded_syms) == {"NVDA", "AAPL", "TSLA", "KBANK"}
    assert len(seeded_syms) == 4

    add = client.post("/secure/watchlist/delta")
    assert add.status_code == 200
    assert add.json()["symbol"] == "DELTA"
    assert add.json()["watched"] is True
    assert add.json()["asset"]["price"] == 148.50

    after_add = [a["symbol"] for a in client.get("/secure/watchlist").json()]
    assert "DELTA" in after_add

    rem = client.delete("/secure/watchlist/DELTA")
    assert rem.status_code == 200
    assert rem.json()["watched"] is False

    after_rem = [a["symbol"] for a in client.get("/secure/watchlist").json()]
    assert "DELTA" not in after_rem

    assert client.post("/secure/watchlist/NOPE").status_code == 404


def test_auth_required_mode(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("KINVEST_REQUIRE_AUTH", "true")
    assert client.get("/secure/watchlist").status_code == 401
    assert (
        client.get("/secure/watchlist", headers={"Authorization": "Bearer bad-token"}).status_code
        == 401
    )
    ok = client.get(
        "/secure/watchlist",
        headers={"Authorization": "Bearer demo-kinvest-token"},
    )
    assert ok.status_code == 200
