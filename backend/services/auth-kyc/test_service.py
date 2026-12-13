"""Comprehensive pytest suite for the Auth, Session & KYC microservice."""

from __future__ import annotations

import importlib.util
import sys
import time
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

import pytest
from fastapi.testclient import TestClient

from backend.shared.auth import DEMO_CUSTOMER_NAME, DEMO_OTP, DEMO_PHONE, DEMO_PIN, DEMO_TOKEN
from backend.shared.db import DEMO_USER_ID, db_session, init_db

_MAIN_PATH = Path(__file__).resolve().parent / "main.py"
_SPEC = importlib.util.spec_from_file_location("auth_kyc_main", _MAIN_PATH)
assert _SPEC is not None and _SPEC.loader is not None
_MODULE = importlib.util.module_from_spec(_SPEC)
sys.modules["auth_kyc_main"] = _MODULE
_SPEC.loader.exec_module(_MODULE)
app = _MODULE.app


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "kinvest_auth_test.db"
    monkeypatch.setenv("KINVEST_DB_PATH", str(db_file))
    monkeypatch.setenv("KINVEST_REQUIRE_AUTH", "false")
    init_db(db_file)
    with TestClient(app) as test_client:
        yield test_client


def test_health_endpoint(client: TestClient) -> None:
    res = client.get("/health")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "ok"
    assert data["service"] == "auth-kyc"
    assert data["port"] == 8001


def test_otp_request_and_verify_happy_path(client: TestClient) -> None:
    req = client.post("/public/auth/otp/request", json={"phone": DEMO_PHONE})
    assert req.status_code == 200
    payload = req.json()
    assert payload["phone"] == DEMO_PHONE
    assert payload["ref"].startswith("REF-")
    assert payload["expires_in"] == 300

    ver = client.post("/public/auth/otp/verify", json={"phone": DEMO_PHONE, "otp": DEMO_OTP})
    assert ver.status_code == 200
    assert ver.json() == {"verified": True, "phone": DEMO_PHONE}


def test_otp_validation_and_error_cases(client: TestClient) -> None:
    bad_phone = client.post("/public/auth/otp/request", json={"phone": "12345"})
    assert bad_phone.status_code == 422

    # Verifying before requesting should fail with 400
    no_req = client.post("/public/auth/otp/verify", json={"phone": DEMO_PHONE, "otp": DEMO_OTP})
    assert no_req.status_code == 400
    assert "Request an OTP first" in no_req.json()["detail"]

    # Request OTP then submit wrong OTP
    assert client.post("/public/auth/otp/request", json={"phone": DEMO_PHONE}).status_code == 200
    wrong_otp = client.post("/public/auth/otp/verify", json={"phone": DEMO_PHONE, "otp": "999999"})
    assert wrong_otp.status_code == 400
    assert DEMO_OTP in wrong_otp.json()["detail"]

    # Non-6-digit OTP fails validation
    short_otp = client.post("/public/auth/otp/verify", json={"phone": DEMO_PHONE, "otp": "123"})
    assert short_otp.status_code == 422

    # Expired OTP challenge
    with db_session() as conn:
        conn.execute(
            "UPDATE otp_challenges SET expires_at = ? WHERE phone = ?",
            (int(time.time()) - 10, DEMO_PHONE),
        )
    expired = client.post("/public/auth/otp/verify", json={"phone": DEMO_PHONE, "otp": DEMO_OTP})
    assert expired.status_code == 400
    assert "expired" in expired.json()["detail"].lower()


def test_full_otp_pin_login_flow_and_token_revocation(client: TestClient) -> None:
    assert client.post("/public/auth/otp/request", json={"phone": DEMO_PHONE}).status_code == 200

    # PIN before OTP verification is rejected
    premature_pin = client.post(
        "/protect/auth/pin/verify",
        json={"phone": DEMO_PHONE, "pin": DEMO_PIN},
    )
    assert premature_pin.status_code == 400
    assert "Verify OTP first" in premature_pin.json()["detail"]

    # Verify OTP then fail with wrong PIN
    assert (
        client.post("/public/auth/otp/verify", json={"phone": DEMO_PHONE, "otp": DEMO_OTP}).status_code
        == 200
    )
    wrong_pin = client.post(
        "/protect/auth/pin/verify",
        json={"phone": DEMO_PHONE, "pin": "000000"},
    )
    assert wrong_pin.status_code == 401
    assert DEMO_PIN in wrong_pin.json()["detail"]

    # Valid PIN issues signed token
    login = client.post(
        "/protect/auth/pin/verify",
        json={"phone": DEMO_PHONE, "pin": DEMO_PIN},
    )
    assert login.status_code == 200
    body = login.json()
    assert body["token_type"] == "bearer"
    token = body["access_token"]
    assert len(token.split(".")) == 3
    assert body["user"]["id"] == DEMO_USER_ID
    assert body["user"]["customer_name"] == DEMO_CUSTOMER_NAME

    # Token works on /protect/auth/session
    headers = {"Authorization": f"Bearer {token}"}
    sess = client.get("/protect/auth/session", headers=headers)
    assert sess.status_code == 200
    sess_data = sess.json()
    assert sess_data["authenticated"] is True
    assert sess_data["is_demo"] is False
    assert sess_data["customer_name"] == DEMO_CUSTOMER_NAME

    # Sign out revokes token
    signout = client.post("/protect/auth/signout", headers=headers)
    assert signout.status_code == 200
    assert signout.json()["signed_out"] is True
    assert signout.json()["revoked"] is True

    # Revoked token is rejected
    after_signout = client.get("/protect/auth/session", headers=headers)
    assert after_signout.status_code == 401


def test_pin_direct_unlock_and_new_phone_provisioning(client: TestClient) -> None:
    # Direct PIN unlock for demo account when no unverified OTP is pending
    res = client.post("/protect/auth/pin/verify", json={"pin": DEMO_PIN})
    assert res.status_code == 200
    assert res.json()["user"]["phone"] == DEMO_PHONE

    # New Thai phone completes OTP + PIN and gets its own user + Pending KYC steps
    new_phone = "0891112222"
    assert client.post("/public/auth/otp/request", json={"phone": new_phone}).status_code == 200
    assert (
        client.post("/public/auth/otp/verify", json={"phone": new_phone, "otp": DEMO_OTP}).status_code
        == 200
    )
    login = client.post("/protect/auth/pin/verify", json={"phone": new_phone, "pin": DEMO_PIN})
    assert login.status_code == 200
    token = login.json()["access_token"]
    assert login.json()["user"]["phone"] == new_phone
    assert login.json()["user"]["verified"] is False

    kyc = client.get("/secure/kyc/status", headers={"Authorization": f"Bearer {token}"})
    assert kyc.status_code == 200
    assert kyc.json()["status"]["NDID identity"] == "Pending"


def test_demo_login_and_auth_enforcement(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    res = client.post("/public/auth/demo-login")
    assert res.status_code == 200
    data = res.json()
    assert data["token_type"] == "bearer"
    assert data["user"]["customer_name"] == DEMO_CUSTOMER_NAME
    assert data["user"]["phone"] == DEMO_PHONE

    # Demo static token works
    demo_sess = client.get(
        "/protect/auth/session",
        headers={"Authorization": f"Bearer {DEMO_TOKEN}"},
    )
    assert demo_sess.status_code == 200
    assert demo_sess.json()["is_demo"] is True

    # Invalid bearer token fails even in demo mode
    bad_tok = client.get(
        "/secure/profile",
        headers={"Authorization": "Bearer not-a-real-token"},
    )
    assert bad_tok.status_code == 401

    # Strict auth mode blocks missing header
    monkeypatch.setenv("KINVEST_REQUIRE_AUTH", "true")
    no_auth = client.get("/secure/profile")
    assert no_auth.status_code == 401

    # Issued token still succeeds in strict auth mode
    with_auth = client.get(
        "/secure/profile",
        headers={"Authorization": f"Bearer {data['access_token']}"},
    )
    assert with_auth.status_code == 200


def test_profile_and_preferences_update(client: TestClient) -> None:
    prof = client.get("/secure/profile")
    assert prof.status_code == 200
    data = prof.json()
    assert data["id"] == DEMO_USER_ID
    assert data["phone"] == DEMO_PHONE
    assert data["customer_name"] == DEMO_CUSTOMER_NAME
    assert data["language"] == "th"
    assert data["biometric_enabled"] is True
    assert data["insurance_active"] is True
    assert data["verified"] is True
    assert data["points"] == 120

    # Empty patch rejected
    empty = client.patch("/secure/profile/preferences", json={})
    assert empty.status_code == 400

    # Invalid language rejected
    bad_lang = client.patch("/secure/profile/preferences", json={"language": "fr"})
    assert bad_lang.status_code == 422

    # Switch to English & disable biometrics
    updated = client.patch(
        "/secure/profile/preferences",
        json={"language": "en", "biometric_enabled": False},
    )
    assert updated.status_code == 200
    assert updated.json()["language"] == "en"
    assert updated.json()["biometric_enabled"] is False

    # Persisted on subsequent GET
    prof_after = client.get("/secure/profile").json()
    assert prof_after["language"] == "en"
    assert prof_after["biometric_enabled"] is False


def test_kyc_status_and_step_updates(client: TestClient) -> None:
    res = client.get("/secure/kyc/status")
    assert res.status_code == 200
    kyc = res.json()
    assert kyc["status"] == {
        "NDID identity": "Verified",
        "DOPA ID-card check": "Verified",
        "Face liveness": "Verified",
        "Suitability test": "Level 4 - Moderately high",
        "FX risk acceptance": "Accepted",
        "US account (Alpaca W-8BEN)": "Active",
    }
    assert [step["id"] for step in kyc["steps"]] == [
        "ndid",
        "dopa",
        "liveness",
        "suitability",
        "fx_risk",
        "us_w8ben",
    ]

    # Update suitability step
    upd = client.post(
        "/secure/kyc/steps/suitability",
        json={"status": "Level 5 - High"},
    )
    assert upd.status_code == 200
    assert upd.json()["status"]["Suitability test"] == "Level 5 - High"

    # Setting core step to Pending toggles user verified=False
    pending = client.post(
        "/secure/kyc/steps/ndid",
        json={"status": "Pending"},
    )
    assert pending.status_code == 200
    assert pending.json()["status"]["NDID identity"] == "Pending"
    assert client.get("/secure/profile").json()["verified"] is False

    # Setting core step back to Verified restores verified=True
    restored = client.post(
        "/secure/kyc/steps/ndid",
        json={"status": "Verified"},
    )
    assert restored.status_code == 200
    assert client.get("/secure/profile").json()["verified"] is True

    # Unknown step returns 404
    unknown = client.post(
        "/secure/kyc/steps/nonexistent",
        json={"status": "Verified"},
    )
    assert unknown.status_code == 404
    assert "Unknown KYC step" in unknown.json()["detail"]

    # Blank status fails validation
    blank = client.post(
        "/secure/kyc/steps/ndid",
        json={"status": "   "},
    )
    assert blank.status_code == 422
