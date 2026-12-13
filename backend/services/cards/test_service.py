"""Comprehensive pytest suite for K Global Debit Card Controls Service (port 8007)."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from backend.services.cards.main import (
    DEFAULT_DAILY_LIMIT_THB,
    DEFAULT_MASKED_NUMBER,
    MAX_DAILY_LIMIT_THB,
    app,
    ensure_initialized,
)
from backend.shared.auth import DEMO_TOKEN, issue_token


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    db_file = tmp_path / "cards_test.db"
    monkeypatch.setenv("KINVEST_DB_PATH", str(db_file))
    monkeypatch.setenv("KINVEST_REQUIRE_AUTH", "false")
    with TestClient(app) as test_client:
        yield test_client


def test_health_endpoint(client: TestClient) -> None:
    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["service"] == "cards"
    assert body["port"] == 8007


def test_get_card_seeded_defaults(client: TestClient) -> None:
    resp = client.get("/secure/card")
    assert resp.status_code == 200
    card = resp.json()
    assert card["masked_number"] == DEFAULT_MASKED_NUMBER
    assert card["network"] == "Mastercard"
    assert card["product"] == "K Global Debit"
    assert card["frozen"] is False
    assert card["daily_limit_thb"] == DEFAULT_DAILY_LIMIT_THB
    assert card["online_enabled"] is True
    assert card["overseas_enabled"] is True
    assert card["contactless_enabled"] is True
    assert card["fcd_usd_auto_spend"] is True
    assert card["fcd_usd_balance"] == 1250.0
    assert card["fcd_usd_account_no"] == "800-1-23456-7"
    assert card["updated_at"]


def test_freeze_and_unfreeze_card_persists(client: TestClient) -> None:
    freeze_resp = client.post("/secure/card/freeze", json={"frozen": True})
    assert freeze_resp.status_code == 200
    assert freeze_resp.json()["frozen"] is True

    check_resp = client.get("/secure/card")
    assert check_resp.status_code == 200
    assert check_resp.json()["frozen"] is True

    unfreeze_resp = client.post("/secure/card/freeze", json={"frozen": False})
    assert unfreeze_resp.status_code == 200
    assert unfreeze_resp.json()["frozen"] is False


def test_update_daily_limit_happy_and_validation(client: TestClient) -> None:
    resp = client.patch("/secure/card/limit", json={"daily_limit_thb": 120000.5})
    assert resp.status_code == 200
    assert resp.json()["daily_limit_thb"] == 120000.5

    zero_resp = client.patch("/secure/card/limit", json={"daily_limit_thb": 0})
    assert zero_resp.status_code == 200
    assert zero_resp.json()["daily_limit_thb"] == 0.0

    neg_resp = client.patch("/secure/card/limit", json={"daily_limit_thb": -100})
    assert neg_resp.status_code == 422

    over_max_resp = client.patch(
        "/secure/card/limit", json={"daily_limit_thb": MAX_DAILY_LIMIT_THB + 1}
    )
    assert over_max_resp.status_code == 422


def test_update_card_controls_partial_and_empty_error(client: TestClient) -> None:
    # Partial update: disable online and overseas only
    resp = client.patch(
        "/secure/card/controls",
        json={"online_enabled": False, "overseas_enabled": False},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["online_enabled"] is False
    assert data["overseas_enabled"] is False
    assert data["contactless_enabled"] is True
    assert data["fcd_usd_auto_spend"] is True

    # Toggle contactless and FCD USD auto-spend without resetting previous fields
    resp2 = client.patch(
        "/secure/card/controls",
        json={"contactless_enabled": False, "fcd_usd_auto_spend": False},
    )
    assert resp2.status_code == 200
    data2 = resp2.json()
    assert data2["online_enabled"] is False
    assert data2["overseas_enabled"] is False
    assert data2["contactless_enabled"] is False
    assert data2["fcd_usd_auto_spend"] is False

    # Empty payload returns 400 with helpful error message
    empty_resp = client.patch("/secure/card/controls", json={})
    assert empty_resp.status_code == 400
    assert "At least one" in empty_resp.json()["detail"] or "Provide at least one" in empty_resp.json()["detail"]


def test_card_transactions_seeded_pagination_and_filters(client: TestClient) -> None:
    # Calling ensure_initialized again must not duplicate seeded transactions
    ensure_initialized()

    resp = client.get("/secure/card/transactions")
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] == 8  # 1 core seed (Starbucks Siam) + 7 card seeds
    assert body["limit"] == 20
    assert body["offset"] == 0
    assert len(body["items"]) == 8
    assert all(item["account"] == "CARD" for item in body["items"])

    titles = {item["title"] for item in body["items"]}
    assert "Starbucks Siam" in titles
    assert "Apple Store Online (FCD USD)" in titles
    assert "GrabFood Bangkok" in titles

    # Pagination
    page1 = client.get("/secure/card/transactions", params={"limit": 3, "offset": 0}).json()
    page2 = client.get("/secure/card/transactions", params={"limit": 3, "offset": 3}).json()
    assert len(page1["items"]) == 3
    assert len(page2["items"]) == 3
    assert page1["total"] == 8
    assert {i["id"] for i in page1["items"]}.isdisjoint({i["id"] for i in page2["items"]})

    # Currency filter (USD)
    usd_resp = client.get("/secure/card/transactions", params={"currency": "USD"}).json()
    assert usd_resp["total"] == 3
    assert all(i["currency"] == "USD" for i in usd_resp["items"])

    # Category filter (FOOD)
    food_resp = client.get("/secure/card/transactions", params={"category": "food"}).json()
    assert food_resp["total"] == 2
    assert all(i["category"] == "FOOD" for i in food_resp["items"])

    # Invalid pagination bounds
    assert client.get("/secure/card/transactions", params={"limit": 0}).status_code == 422
    assert client.get("/secure/card/transactions", params={"offset": -1}).status_code == 422


def test_spend_enforces_freeze_controls_limit_and_fcd_linkage(client: TestClient) -> None:
    # 1. USD spend uses FCD USD wallet when fcd_usd_auto_spend is enabled
    usd_spend = client.post(
        "/secure/card/spend",
        json={
            "merchant": "Amazon US",
            "amount": 50.0,
            "currency": "USD",
            "channel": "ONLINE",
            "category": "SHOPPING",
        },
    )
    assert usd_spend.status_code == 200
    usd_data = usd_spend.json()
    assert usd_data["funding_source"] == "FCD_USD"
    assert usd_data["charged_currency"] == "USD"
    assert usd_data["charged_amount"] == 50.0
    assert usd_data["remaining_wallet_balance"] == 1200.0
    assert usd_data["card"]["fcd_usd_balance"] == 1200.0

    # 2. Disable FCD USD auto-spend -> USD spend charges K Save THB
    client.patch("/secure/card/controls", json={"fcd_usd_auto_spend": False})
    thb_fallback = client.post(
        "/secure/card/spend",
        json={
            "merchant": "OpenAI API",
            "amount": 10.0,
            "currency": "USD",
            "channel": "ONLINE",
            "category": "SUBSCRIPTION",
        },
    )
    assert thb_fallback.status_code == 200
    fb_data = thb_fallback.json()
    assert fb_data["funding_source"] == "SAVE_THB"
    assert fb_data["charged_currency"] == "THB"
    assert fb_data["charged_amount"] == 342.5

    # 3. Channel toggle enforcement
    client.patch("/secure/card/controls", json={"online_enabled": False})
    blocked_online = client.post(
        "/secure/card/spend",
        json={"merchant": "Shopee", "amount": 200.0, "currency": "THB", "channel": "ONLINE"},
    )
    assert blocked_online.status_code == 400
    assert "Online" in blocked_online.json()["detail"]

    client.patch("/secure/card/controls", json={"overseas_enabled": False})
    blocked_overseas = client.post(
        "/secure/card/spend",
        json={"merchant": "Uniqlo Ginza", "amount": 500.0, "currency": "THB", "channel": "OVERSEAS"},
    )
    assert blocked_overseas.status_code == 400
    assert "Overseas" in blocked_overseas.json()["detail"]

    client.patch("/secure/card/controls", json={"contactless_enabled": False})
    blocked_tap = client.post(
        "/secure/card/spend",
        json={"merchant": "MRT Contactless", "amount": 35.0, "currency": "THB", "channel": "CONTACTLESS"},
    )
    assert blocked_tap.status_code == 400
    assert "Contactless" in blocked_tap.json()["detail"]

    # 4. Daily limit enforcement
    client.patch("/secure/card/limit", json={"daily_limit_thb": 1000.0})
    over_limit = client.post(
        "/secure/card/spend",
        json={"merchant": "Central Department Store", "amount": 1500.0, "currency": "THB", "channel": "POS"},
    )
    assert over_limit.status_code == 400
    assert "daily spending limit" in over_limit.json()["detail"].lower()

    # 5. Freeze enforcement
    client.post("/secure/card/freeze", json={"frozen": True})
    frozen_spend = client.post(
        "/secure/card/spend",
        json={"merchant": "Cafe Amazon", "amount": 75.0, "currency": "THB", "channel": "POS"},
    )
    assert frozen_spend.status_code == 400
    assert "frozen" in frozen_spend.json()["detail"].lower()

    # 6. Validation errors on spend request
    bad_amount = client.post(
        "/secure/card/spend",
        json={"merchant": "Test", "amount": 0, "currency": "THB", "channel": "POS"},
    )
    assert bad_amount.status_code == 422


def test_auth_modes_and_non_demo_user_initialization(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("KINVEST_DB_PATH", str(tmp_path / "auth_cards.db"))
    monkeypatch.setenv("KINVEST_REQUIRE_AUTH", "true")

    with TestClient(app) as auth_client:
        # Unauthenticated request rejected when KINVEST_REQUIRE_AUTH=true
        assert auth_client.get("/secure/card").status_code == 401
        assert (
            auth_client.get("/secure/card", headers={"Authorization": "Bearer invalid"}).status_code
            == 401
        )

        # Demo bearer token accepted
        demo_resp = auth_client.get(
            "/secure/card", headers={"Authorization": f"Bearer {DEMO_TOKEN}"}
        )
        assert demo_resp.status_code == 200
        assert demo_resp.json()["masked_number"] == DEFAULT_MASKED_NUMBER

        # Signed JWT for another user auto-initializes their card controls
        custom_token = issue_token(
            user_id="user-custom-999",
            phone="0899998888",
            customer_name="Niran K.",
        )
        custom_resp = auth_client.get(
            "/secure/card", headers={"Authorization": f"Bearer {custom_token}"}
        )
        assert custom_resp.status_code == 200
        assert custom_resp.json()["daily_limit_thb"] == DEFAULT_DAILY_LIMIT_THB
