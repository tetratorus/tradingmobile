"""Comprehensive pytest suite for the Cash Savings & Transfers Service (port 8002)."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

SERVICE_MAIN = Path(__file__).resolve().parent / "main.py"
_spec = importlib.util.spec_from_file_location("cash_transfer_main", SERVICE_MAIN)
assert _spec is not None and _spec.loader is not None
_module = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = _module
_spec.loader.exec_module(_module)

app = _module.app
seed_cash_transfer_data = _module.seed_cash_transfer_data

from backend.shared.auth import DEMO_TOKEN, issue_token  # noqa: E402


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "kinvest_cash_transfer_test.db"
    monkeypatch.setenv("KINVEST_DB_PATH", str(db_file))
    monkeypatch.setenv("KINVEST_REQUIRE_AUTH", "false")
    with TestClient(app) as tc:
        yield tc


def test_health_endpoint(client: TestClient):
    res = client.get("/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["service"] == "cash-transfer"
    assert body["port"] == 8002


def test_get_save_account_seeded_defaults(client: TestClient):
    res = client.get("/secure/save/account")
    assert res.status_code == 200
    data = res.json()
    assert data["account_no"] == "123-4-56789-0"
    assert data["currency"] == "THB"
    assert data["balance_thb"] == pytest.approx(125430.50)
    assert data["interest_rate_pa"] == pytest.approx(1.5)
    assert data["accrued_interest_thb"] == pytest.approx(82.14)

    # Calling seed again must be idempotent and keep the same balance.
    seed_cash_transfer_data()
    res2 = client.get("/secure/save/account")
    assert res2.status_code == 200
    assert res2.json()["balance_thb"] == pytest.approx(125430.50)


def test_deposit_happy_path_and_persistence(client: TestClient):
    res = client.post(
        "/secure/save/deposit",
        json={"amount": 5000.25, "note": "Bonus top-up"},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["balance_thb"] == pytest.approx(130430.75)
    assert body["account"]["balance_thb"] == pytest.approx(130430.75)
    txn = body["transaction"]
    assert txn["account"] == "SAVE"
    assert txn["category"] == "DEPOSIT"
    assert txn["amount"] == pytest.approx(5000.25)
    assert txn["currency"] == "THB"
    assert "Bonus top-up" in txn["title"]
    assert txn["ref_code"].startswith("DEP-")

    # Confirm persisted in SQLite
    acct = client.get("/secure/save/account").json()
    assert acct["balance_thb"] == pytest.approx(130430.75)

    # Deposit without note uses default title
    res2 = client.post("/secure/save/deposit", json={"amount": 100.0})
    assert res2.status_code == 200
    assert res2.json()["transaction"]["title"] == "K Save Deposit"
    assert res2.json()["balance_thb"] == pytest.approx(130530.75)


@pytest.mark.parametrize("bad_amount", [0, -100, 0.001])
def test_deposit_validation_errors(client: TestClient, bad_amount: float):
    res = client.post("/secure/save/deposit", json={"amount": bad_amount})
    assert res.status_code == 422


def test_withdraw_happy_path_and_insufficient_balance(client: TestClient):
    res = client.post(
        "/secure/save/withdraw",
        json={"amount": 2500.50, "note": "ATM Central"},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["balance_thb"] == pytest.approx(122930.00)
    txn = body["transaction"]
    assert txn["account"] == "SAVE"
    assert txn["category"] == "WITHDRAWAL"
    assert txn["amount"] == pytest.approx(-2500.50)
    assert txn["ref_code"].startswith("WDR-")
    assert "ATM Central" in txn["title"]

    # Attempt to withdraw more than available balance
    over = client.post("/secure/save/withdraw", json={"amount": 200000.0})
    assert over.status_code == 400
    assert "Insufficient balance" in over.json()["detail"]

    # Balance must remain unchanged after failed withdrawal
    acct = client.get("/secure/save/account").json()
    assert acct["balance_thb"] == pytest.approx(122930.00)


def test_withdraw_validation_errors(client: TestClient):
    assert client.post("/secure/save/withdraw", json={"amount": 0}).status_code == 422
    assert client.post("/secure/save/withdraw", json={"amount": -50}).status_code == 422


def test_list_banks(client: TestClient):
    res = client.get("/secure/transfer/banks")
    assert res.status_code == 200
    banks = res.json()["banks"]
    codes = {b["code"] for b in banks}
    assert {"KBANK", "SCB", "BBL", "KTB", "KKP", "PromptPay"} == codes
    for bank in banks:
        assert bank["fee_thb"] == 0.0
        assert bank["supports_instant"] is True
        assert bank["name_th"]


def test_transfer_interbank_and_promptpay_happy_paths(client: TestClient):
    # PromptPay 10-digit mobile with hyphens
    res_pp = client.post(
        "/secure/transfer/confirm",
        json={
            "bank": "PromptPay",
            "account": "089-123-4567",
            "amount": 1500.0,
            "note": "Dinner split",
        },
    )
    assert res_pp.status_code == 200
    pp = res_pp.json()
    assert pp["status"] == "CONFIRMED"
    assert pp["bank"] == "PromptPay"
    assert pp["fee_thb"] == 0.0
    assert pp["balance_thb"] == pytest.approx(123930.50)
    assert pp["transaction"]["category"] == "TRANSFER"
    assert pp["transaction"]["amount"] == pytest.approx(-1500.0)
    assert "Transfer to PromptPay 089-123-4567" in pp["transaction"]["title"]
    assert "Dinner split" in pp["transaction"]["title"]

    # PromptPay 13-digit Thai National ID
    res_nid = client.post(
        "/secure/transfer/confirm",
        json={
            "bank": "PromptPay",
            "account": "1-1007-00123-45-6",
            "amount": 500.0,
        },
    )
    assert res_nid.status_code == 200
    assert res_nid.json()["balance_thb"] == pytest.approx(123430.50)

    # Thai interbank transfers (SCB, BBL, KTB, KBANK)
    for bank_code, acct_no, amt in [
        ("SCB", "014-2-99881-2", 1000.0),
        ("BBL", "101-8-44552-1", 2000.0),
        ("KTB", "006-1-77234-9", 500.0),
        ("KBANK", "098-7-65432-1", 430.50),
    ]:
        r = client.post(
            "/secure/transfer/confirm",
            json={"bank": bank_code, "account": acct_no, "amount": amt},
        )
        assert r.status_code == 200
        assert r.json()["bank"] == bank_code

    acct = client.get("/secure/save/account").json()
    assert acct["balance_thb"] == pytest.approx(119500.00)


def test_transfer_validation_and_insufficient_balance(client: TestClient):
    # Insufficient balance
    res = client.post(
        "/secure/transfer/confirm",
        json={"bank": "SCB", "account": "014-2-99881-2", "amount": 500000.0},
    )
    assert res.status_code == 400
    assert "Insufficient balance" in res.json()["detail"]

    # Non-digit characters in account
    res_alpha = client.post(
        "/secure/transfer/confirm",
        json={"bank": "KBANK", "account": "123-4-ABCDE-0", "amount": 100.0},
    )
    assert res_alpha.status_code == 400
    assert "Invalid account number" in res_alpha.json()["detail"]

    # Too short (<10 chars fails Pydantic minLength=10)
    res_short = client.post(
        "/secure/transfer/confirm",
        json={"bank": "BBL", "account": "123456789", "amount": 100.0},
    )
    assert res_short.status_code == 422

    # 10 chars with hyphens -> fewer than 10 digits
    res_short_digits = client.post(
        "/secure/transfer/confirm",
        json={"bank": "BBL", "account": "123-45-678", "amount": 100.0},
    )
    assert res_short_digits.status_code == 400

    # PromptPay with 11 digits (must be 10 or 13)
    res_pp_bad = client.post(
        "/secure/transfer/confirm",
        json={"bank": "PromptPay", "account": "08123456789", "amount": 100.0},
    )
    assert res_pp_bad.status_code == 400
    assert "PromptPay" in res_pp_bad.json()["detail"]

    # Unsupported bank
    res_bank = client.post(
        "/secure/transfer/confirm",
        json={"bank": "UNKNOWN", "account": "1234567890", "amount": 100.0},
    )
    assert res_bank.status_code == 422


def test_transactions_seeded_pagination_and_filters(client: TestClient):
    # Full seeded history should include core + rich Thai transactions
    res = client.get("/secure/save/transactions", params={"limit": 50, "offset": 0})
    assert res.status_code == 200
    body = res.json()
    assert body["total"] >= 18
    assert len(body["items"]) == body["total"]
    assert body["limit"] == 50
    assert body["offset"] == 0

    # Pagination returns disjoint slices with consistent total
    page1 = client.get("/secure/save/transactions", params={"limit": 5, "offset": 0}).json()
    page2 = client.get("/secure/save/transactions", params={"limit": 5, "offset": 5}).json()
    assert len(page1["items"]) == 5
    assert len(page2["items"]) == 5
    assert page1["total"] == page2["total"]
    ids1 = {item["id"] for item in page1["items"]}
    ids2 = {item["id"] for item in page2["items"]}
    assert ids1.isdisjoint(ids2)

    # Filter by account
    card_txns = client.get("/secure/save/transactions", params={"account": "CARD"}).json()
    assert card_txns["total"] >= 3
    assert all(t["account"] == "CARD" for t in card_txns["items"])

    # Filter by category (case-insensitive)
    transfer_txns = client.get(
        "/secure/save/transactions", params={"category": "transfer"}
    ).json()
    assert transfer_txns["total"] >= 3
    assert all(t["category"] == "TRANSFER" for t in transfer_txns["items"])

    # Combined account + category filter
    save_util = client.get(
        "/secure/save/transactions",
        params={"account": "SAVE", "category": "UTILITIES"},
    ).json()
    assert save_util["total"] >= 2
    assert all(t["account"] == "SAVE" and t["category"] == "UTILITIES" for t in save_util["items"])

    # Invalid query params
    assert client.get("/secure/save/transactions", params={"account": "INVALID"}).status_code == 422
    assert client.get("/secure/save/transactions", params={"limit": 200}).status_code == 422


def test_auth_demo_token_signed_token_and_strict_mode(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
):
    # Demo Bearer token succeeds
    res_demo = client.get(
        "/secure/save/account",
        headers={"Authorization": f"Bearer {DEMO_TOKEN}"},
    )
    assert res_demo.status_code == 200

    # Signed token succeeds
    signed = issue_token()
    res_signed = client.get(
        "/secure/save/account",
        headers={"Authorization": f"Bearer {signed}"},
    )
    assert res_signed.status_code == 200

    # Invalid token fails with 401
    res_bad = client.get(
        "/secure/save/account",
        headers={"Authorization": "Bearer not-a-valid-token"},
    )
    assert res_bad.status_code == 401

    # Strict auth mode rejects unauthenticated requests
    monkeypatch.setenv("KINVEST_REQUIRE_AUTH", "true")
    assert client.get("/secure/save/account").status_code == 401
    assert (
        client.get(
            "/secure/save/account",
            headers={"Authorization": f"Bearer {signed}"},
        ).status_code
        == 200
    )
