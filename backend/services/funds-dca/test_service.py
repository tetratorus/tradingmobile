"""Comprehensive pytest suite for the KAsset Mutual Funds & Monthly DCA Service."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

_SERVICE_DIR = Path(__file__).resolve().parent
_REPO_ROOT = _SERVICE_DIR.parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))


def _load_service_module():
    spec = importlib.util.spec_from_file_location("funds_dca_main", _SERVICE_DIR / "main.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


funds_main = _load_service_module()


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "test_kinvest.db"
    monkeypatch.setenv("KINVEST_DB_PATH", str(db_file))
    monkeypatch.setenv("KINVEST_REQUIRE_AUTH", "false")
    funds_main._CANDLE_CACHE.clear()
    funds_main.init_funds_db()
    with TestClient(funds_main.app) as test_client:
        yield test_client


# -------------------- Health --------------------


def test_health(client: TestClient):
    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["service"] == "funds-dca"
    assert body["port"] == 8005


# -------------------- Public Funds Catalog --------------------


def test_list_funds_seeded(client: TestClient):
    resp = client.get("/public/funds")
    assert resp.status_code == 200
    funds = resp.json()
    symbols = {f["symbol"] for f in funds}
    expected = {"K-USA-A", "K-GTECH", "K-FIXED", "K-SET50", "K-GOLD-A", "K-VIETNAM", "K-CHINA"}
    assert expected.issubset(symbols)

    for fund in funds:
        assert fund["nav"] > 0
        assert fund["prev_nav"] > 0
        assert 1 <= fund["risk_level"] <= 8
        assert fund["expense_ratio"] > 0
        assert fund["min_investment_thb"] == 100.0
        assert isinstance(fund["fact_sheet"], dict)
        assert fund["fact_sheet"].get("amc")


def test_list_funds_filters(client: TestClient):
    resp_risk = client.get("/public/funds", params={"max_risk": 5})
    assert resp_risk.status_code == 200
    low_risk = resp_risk.json()
    assert len(low_risk) >= 1
    assert all(f["risk_level"] <= 5 for f in low_risk)
    assert any(f["symbol"] == "K-FIXED" for f in low_risk)

    resp_cat = client.get("/public/funds", params={"category": "tech"})
    assert resp_cat.status_code == 200
    assert [f["symbol"] for f in resp_cat.json()] == ["K-GTECH"]

    resp_search = client.get("/public/funds", params={"search": "vietnam"})
    assert resp_search.status_code == 200
    assert [f["symbol"] for f in resp_search.json()] == ["K-VIETNAM"]


def test_get_fund_detail_happy_and_404(client: TestClient):
    resp = client.get("/public/funds/k-usa-a")
    assert resp.status_code == 200
    fund = resp.json()
    assert fund["symbol"] == "K-USA-A"
    assert fund["name"] == "K US Equity Fund"
    assert fund["nav"] == pytest.approx(18.4521, rel=1e-4)
    assert "master_fund" in fund["fact_sheet"]
    assert len(fund["fact_sheet"]["top_holdings"]) >= 3

    missing = client.get("/public/funds/K-UNKNOWN")
    assert missing.status_code == 404
    assert "K-UNKNOWN" in missing.json()["detail"]


# -------------------- Historical NAV Candles --------------------


@pytest.mark.parametrize("range_key,expected_len", [
    ("1D", 24),
    ("1W", 7),
    ("1M", 30),
    ("3M", 90),
    ("1Y", 52),
    ("ALL", 60),
])
def test_fund_candles_all_ranges(client: TestClient, range_key: str, expected_len: int):
    detail = client.get("/public/funds/K-USA-A").json()
    resp = client.get("/public/funds/K-USA-A/candles", params={"range": range_key})
    assert resp.status_code == 200
    candles = resp.json()
    assert len(candles) == expected_len

    prev_ts = 0
    for c in candles:
        assert c["ts"] > prev_ts
        prev_ts = c["ts"]
        assert c["low"] > 0
        assert c["low"] <= min(c["open"], c["close"]) + 1e-6
        assert c["high"] >= max(c["open"], c["close"]) - 1e-6

    assert candles[-1]["close"] == pytest.approx(detail["nav"], rel=1e-4)


def test_fund_candles_deterministic_cache_and_errors(client: TestClient):
    r1 = client.get("/public/funds/K-GTECH/candles", params={"range": "1M"})
    r2 = client.get("/public/funds/K-GTECH/candles", params={"range": "1M"})
    assert r1.status_code == 200
    assert r1.json() == r2.json()

    bad_range = client.get("/public/funds/K-GTECH/candles", params={"range": "5Y"})
    assert bad_range.status_code == 422

    bad_sym = client.get("/public/funds/NO-SUCH-FUND/candles", params={"range": "1M"})
    assert bad_sym.status_code == 404


# -------------------- Lump-Sum Buy & Redeem --------------------


def test_buy_fund_happy_path_and_orders(client: TestClient):
    resp = client.post("/secure/funds/buy", json={"symbol": "K-GTECH", "amount_thb": 5000.0})
    assert resp.status_code == 200
    order = resp.json()
    assert order["symbol"] == "K-GTECH"
    assert order["market"] == "FUND"
    assert order["side"] == "BUY"
    assert order["currency"] == "THB"
    assert order["status"] == "FILLED"
    assert order["amount"] == pytest.approx(5000.0)
    assert order["qty"] == pytest.approx(5000.0 / 12.1033, rel=1e-4)
    assert order["remaining_balance_thb"] == pytest.approx(125430.50 - 5000.0, abs=0.01)
    assert order["holding_units"] == pytest.approx(order["qty"], rel=1e-4)

    # Buy into existing seeded K-USA-A holding (820.5 units)
    resp2 = client.post("/secure/funds/buy", json={"symbol": "K-USA-A", "amount_thb": 1000.0})
    assert resp2.status_code == 200
    order2 = resp2.json()
    assert order2["holding_units"] > 820.5

    # Verify /secure/funds/orders returns newest first
    orders_resp = client.get("/secure/funds/orders")
    assert orders_resp.status_code == 200
    orders = orders_resp.json()
    assert len(orders) == 2
    assert orders[0]["id"] == order2["id"]
    assert orders[1]["id"] == order["id"]

    # Symbol filter on /secure/funds/orders
    filtered = client.get("/secure/funds/orders", params={"symbol": "K-GTECH"}).json()
    assert len(filtered) == 1
    assert filtered[0]["symbol"] == "K-GTECH"


def test_buy_fund_validation_errors(client: TestClient):
    # Below 100 THB minimum
    r_min = client.post("/secure/funds/buy", json={"symbol": "K-USA-A", "amount_thb": 50.0})
    assert r_min.status_code == 422

    # Insufficient K Save balance (seeded balance is 125,430.50 THB)
    r_bal = client.post("/secure/funds/buy", json={"symbol": "K-USA-A", "amount_thb": 999999.0})
    assert r_bal.status_code == 400
    assert "Insufficient THB balance" in r_bal.json()["detail"]

    # Unknown fund
    r_404 = client.post("/secure/funds/buy", json={"symbol": "K-BOGUS", "amount_thb": 1000.0})
    assert r_404.status_code == 404


def test_redeem_fund_by_units_and_amount_and_full_exit(client: TestClient):
    # Seeded holding for K-USA-A is 820.5 units
    r_units = client.post("/secure/funds/redeem", json={"symbol": "K-USA-A", "units": 100.0})
    assert r_units.status_code == 200
    o1 = r_units.json()
    assert o1["side"] == "SELL"
    assert o1["qty"] == pytest.approx(100.0, rel=1e-4)
    assert o1["amount"] == pytest.approx(100.0 * 18.4521, abs=0.02)
    assert o1["holding_units"] == pytest.approx(720.5, rel=1e-4)
    assert o1["remaining_balance_thb"] == pytest.approx(125430.50 + o1["amount"], abs=0.02)

    # Redeem by amount_thb
    r_amt = client.post("/secure/funds/redeem", json={"symbol": "K-USA-A", "amount_thb": 1845.21})
    assert r_amt.status_code == 200
    o2 = r_amt.json()
    assert o2["qty"] == pytest.approx(100.0, rel=1e-3)
    assert o2["holding_units"] == pytest.approx(620.5, rel=1e-3)

    # Full redemption of remaining units removes the holding
    r_all = client.post("/secure/funds/redeem", json={"symbol": "K-USA-A", "units": o2["holding_units"]})
    assert r_all.status_code == 200
    assert r_all.json()["holding_units"] == 0.0

    # Redeeming again now fails with 400
    r_empty = client.post("/secure/funds/redeem", json={"symbol": "K-USA-A", "units": 1.0})
    assert r_empty.status_code == 400


def test_redeem_fund_validation_errors(client: TestClient):
    # Neither units nor amount_thb
    r_none = client.post("/secure/funds/redeem", json={"symbol": "K-USA-A"})
    assert r_none.status_code == 400

    # Both units and amount_thb
    r_both = client.post("/secure/funds/redeem", json={"symbol": "K-USA-A", "units": 10.0, "amount_thb": 200.0})
    assert r_both.status_code == 400

    # Too many units
    r_over = client.post("/secure/funds/redeem", json={"symbol": "K-USA-A", "units": 5000.0})
    assert r_over.status_code == 400
    assert "Insufficient units" in r_over.json()["detail"]

    # Fund not held
    r_no_hold = client.post("/secure/funds/redeem", json={"symbol": "K-CHINA", "units": 10.0})
    assert r_no_hold.status_code == 400

    # Unknown fund
    r_404 = client.post("/secure/funds/redeem", json={"symbol": "K-NOPE", "units": 1.0})
    assert r_404.status_code == 404


# -------------------- Monthly DCA Plans --------------------


def test_dca_plan_full_lifecycle(client: TestClient):
    # Seeded plan exists
    initial = client.get("/secure/dca/plans")
    assert initial.status_code == 200
    plans = initial.json()
    assert any(p["id"] == "dca-seed-1" and p["symbol"] == "K-USA-A" and p["status"] == "ACTIVE" for p in plans)

    # Create a new monthly DCA plan
    created = client.post(
        "/secure/dca/plans",
        json={"symbol": "K-SET50", "amount_thb": 3000.0, "day_of_month": 15},
    )
    assert created.status_code == 200
    plan = created.json()
    plan_id = plan["id"]
    assert plan["symbol"] == "K-SET50"
    assert plan["amount_thb"] == 3000.0
    assert plan["day_of_month"] == 15
    assert plan["status"] == "ACTIVE"

    # Pause plan and update amount/day
    paused = client.patch(
        f"/secure/dca/plans/{plan_id}",
        json={"status": "PAUSED", "amount_thb": 4500.0, "day_of_month": 20},
    )
    assert paused.status_code == 200
    p_body = paused.json()
    assert p_body["status"] == "PAUSED"
    assert p_body["amount_thb"] == 4500.0
    assert p_body["day_of_month"] == 20

    # Filter by status=PAUSED
    paused_list = client.get("/secure/dca/plans", params={"status": "PAUSED"}).json()
    assert [p["id"] for p in paused_list] == [plan_id]

    # Resume plan
    resumed = client.patch(f"/secure/dca/plans/{plan_id}", json={"status": "ACTIVE"})
    assert resumed.status_code == 200
    assert resumed.json()["status"] == "ACTIVE"

    # Delete plan
    deleted = client.delete(f"/secure/dca/plans/{plan_id}")
    assert deleted.status_code == 200
    assert deleted.json() == {"deleted": True, "id": plan_id}

    # Deleting again returns 404
    deleted_again = client.delete(f"/secure/dca/plans/{plan_id}")
    assert deleted_again.status_code == 404


def test_dca_plan_validation_errors(client: TestClient):
    # Amount below 100 THB
    r_amt = client.post(
        "/secure/dca/plans",
        json={"symbol": "K-USA-A", "amount_thb": 50.0, "day_of_month": 10},
    )
    assert r_amt.status_code == 422

    # Invalid day of month (> 28)
    r_day = client.post(
        "/secure/dca/plans",
        json={"symbol": "K-USA-A", "amount_thb": 500.0, "day_of_month": 31},
    )
    assert r_day.status_code == 422

    # Unknown fund
    r_fund = client.post(
        "/secure/dca/plans",
        json={"symbol": "K-INVALID", "amount_thb": 500.0, "day_of_month": 10},
    )
    assert r_fund.status_code == 404

    # Empty PATCH payload
    r_empty = client.patch("/secure/dca/plans/dca-seed-1", json={})
    assert r_empty.status_code == 400

    # PATCH non-existent plan
    r_missing = client.patch("/secure/dca/plans/dca-missing", json={"status": "PAUSED"})
    assert r_missing.status_code == 404


# -------------------- Auth Enforcement --------------------


def test_auth_required_mode(client: TestClient, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("KINVEST_REQUIRE_AUTH", "true")

    # Public routes remain accessible without auth
    assert client.get("/public/funds").status_code == 200

    # Secure routes reject missing or invalid tokens
    assert client.get("/secure/dca/plans").status_code == 401
    assert client.get("/secure/dca/plans", headers={"Authorization": "Bearer bad-token"}).status_code == 401

    # Demo token succeeds
    ok = client.get("/secure/dca/plans", headers={"Authorization": "Bearer demo-kinvest-token"})
    assert ok.status_code == 200
