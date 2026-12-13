"""Auth, Session & KYC microservice (port 8001) for K+ Invest."""

import random
import re
import sys
import time
from pathlib import Path
from typing import Dict, List, Literal, Optional

# Ensure repository root is importable when running `uvicorn main:app` directly.
_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from fastapi import Depends, HTTPException, status
from pydantic import BaseModel, Field, field_validator

from backend.shared.auth import (
    DEMO_CUSTOMER_NAME,
    DEMO_OTP,
    DEMO_PHONE,
    DEMO_PIN,
    DEMO_TOKEN,
    AuthContext,
    get_current_user,
    issue_token,
    revoke_token,
)
from backend.shared.db import DEMO_USER_ID, db_session, init_db, utc_now_iso
from backend.shared.http_app import create_app

SERVICE_NAME = "auth-kyc"
SERVICE_TITLE = "K+ Invest Auth, Session & KYC Service"
SERVICE_PORT = 8001
OTP_TTL_SECONDS = 300

_THAI_PHONE_RE = re.compile(r"^0\d{9}$")
_SIX_DIGIT_RE = re.compile(r"^\d{6}$")

_KYC_STEP_ORDER = [
    "ndid",
    "dopa",
    "liveness",
    "suitability",
    "fx_risk",
    "us_w8ben",
]
_CORE_VERIFICATION_STEPS = {"ndid", "dopa", "liveness"}

_AUTH_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS otp_challenges (
    phone TEXT PRIMARY KEY,
    ref TEXT NOT NULL,
    otp_code TEXT NOT NULL,
    verified INTEGER NOT NULL DEFAULT 0,
    expires_at INTEGER NOT NULL,
    created_at TEXT NOT NULL
);
"""


def _ensure_tables() -> None:
    """Ensure shared core tables and auth-specific tables exist in the active SQLite DB."""
    init_db()
    with db_session() as conn:
        conn.executescript(_AUTH_SCHEMA_SQL)


# ---------------------------------------------------------------------------
# Pydantic Models
# ---------------------------------------------------------------------------


class OtpRequestBody(BaseModel):
    phone: str = Field(..., examples=[DEMO_PHONE])

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value: str) -> str:
        cleaned = value.strip()
        if not _THAI_PHONE_RE.match(cleaned):
            raise ValueError("Enter a 10-digit Thai mobile number starting with 0 (e.g. 0812345678)")
        return cleaned


class OtpRequestResponse(BaseModel):
    ref: str
    phone: str
    expires_in: int = OTP_TTL_SECONDS


class OtpVerifyBody(BaseModel):
    phone: str = Field(..., examples=[DEMO_PHONE])
    otp: str = Field(..., examples=[DEMO_OTP])

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value: str) -> str:
        cleaned = value.strip()
        if not _THAI_PHONE_RE.match(cleaned):
            raise ValueError("Enter a 10-digit Thai mobile number starting with 0 (e.g. 0812345678)")
        return cleaned

    @field_validator("otp")
    @classmethod
    def validate_otp(cls, value: str) -> str:
        cleaned = value.strip()
        if not _SIX_DIGIT_RE.match(cleaned):
            raise ValueError("OTP must be a 6-digit numeric code")
        return cleaned


class OtpVerifyResponse(BaseModel):
    verified: bool
    phone: str


class PinVerifyBody(BaseModel):
    phone: Optional[str] = Field(default=None, examples=[DEMO_PHONE])
    pin: str = Field(..., examples=[DEMO_PIN])

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip()
        if not _THAI_PHONE_RE.match(cleaned):
            raise ValueError("Enter a 10-digit Thai mobile number starting with 0 (e.g. 0812345678)")
        return cleaned

    @field_validator("pin")
    @classmethod
    def validate_pin(cls, value: str) -> str:
        cleaned = value.strip()
        if not _SIX_DIGIT_RE.match(cleaned):
            raise ValueError("PIN must be a 6-digit numeric code")
        return cleaned


class UserProfile(BaseModel):
    id: str
    phone: str
    customer_name: str
    email: str
    language: Literal["th", "en"]
    biometric_enabled: bool
    insurance_active: bool
    verified: bool
    points: int


class AuthTokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserProfile


class SignOutResponse(BaseModel):
    signed_out: bool
    revoked: bool
    user_id: str


class SessionResponse(BaseModel):
    authenticated: bool
    is_demo: bool
    user_id: str
    phone: str
    customer_name: str
    user: UserProfile


class PreferencesUpdateBody(BaseModel):
    language: Optional[Literal["th", "en"]] = None
    biometric_enabled: Optional[bool] = None


class KycStep(BaseModel):
    id: str
    label: str
    status: str
    updated_at: str


class KycStatusResponse(BaseModel):
    status: Dict[str, str]
    steps: List[KycStep]


class KycStepUpdateBody(BaseModel):
    status: str = Field(..., min_length=1, max_length=120)

    @field_validator("status")
    @classmethod
    def validate_status(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("KYC step status must not be empty")
        return cleaned


# ---------------------------------------------------------------------------
# Data Access Helpers
# ---------------------------------------------------------------------------


def _row_to_profile(row) -> UserProfile:
    return UserProfile(
        id=str(row["id"]),
        phone=str(row["phone"]),
        customer_name=str(row["customer_name"]),
        email=str(row["email"]),
        language="en" if str(row["language"]).lower() == "en" else "th",
        biometric_enabled=bool(row["biometric_enabled"]),
        insurance_active=bool(row["insurance_active"]),
        verified=bool(row["kyc_verified"]),
        points=int(row["points"]),
    )


def _get_user_by_id(user_id: str) -> UserProfile:
    _ensure_tables()
    with db_session() as conn:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if row is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Customer profile '{user_id}' not found",
            )
        return _row_to_profile(row)


def _get_or_create_user_by_phone(phone: str) -> UserProfile:
    _ensure_tables()
    with db_session() as conn:
        row = conn.execute("SELECT * FROM users WHERE phone = ?", (phone,)).fetchone()
        if row is not None:
            return _row_to_profile(row)

        user_id = f"user-{phone}"
        now = utc_now_iso()
        conn.execute(
            """
            INSERT INTO users (id, phone, customer_name, email, language, biometric_enabled, insurance_active, points, kyc_verified, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                user_id,
                phone,
                f"K+ Customer ({phone[-4:]})",
                f"user.{phone[-4:]}@kinvest.th",
                "th",
                1,
                0,
                0,
                0,
                now,
            ),
        )
        default_steps = [
            ("ndid", "NDID identity", "Pending"),
            ("dopa", "DOPA ID-card check", "Pending"),
            ("liveness", "Face liveness", "Pending"),
            ("suitability", "Suitability test", "Pending"),
            ("fx_risk", "FX risk acceptance", "Pending"),
            ("us_w8ben", "US account (Alpaca W-8BEN)", "Pending"),
        ]
        conn.executemany(
            "INSERT OR IGNORE INTO kyc_steps (id, user_id, label, status, updated_at) VALUES (?, ?, ?, ?, ?)",
            [(f"{user_id}:{sid}", user_id, label, st, now) for sid, label, st in default_steps],
        )
        created = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        return _row_to_profile(created)


def _normalize_step_id(raw_id: str, user_id: str) -> str:
    prefix = f"{user_id}:"
    return raw_id[len(prefix) :] if raw_id.startswith(prefix) else raw_id


def _load_kyc_status(user_id: str) -> KycStatusResponse:
    _ensure_tables()
    with db_session() as conn:
        rows = conn.execute(
            "SELECT id, label, status, updated_at FROM kyc_steps WHERE user_id = ?",
            (user_id,),
        ).fetchall()

    order_index = {step_id: idx for idx, step_id in enumerate(_KYC_STEP_ORDER)}
    steps = [
        KycStep(
            id=_normalize_step_id(str(r["id"]), user_id),
            label=str(r["label"]),
            status=str(r["status"]),
            updated_at=str(r["updated_at"]),
        )
        for r in rows
    ]
    steps.sort(key=lambda s: (order_index.get(s.id, 999), s.id))
    status_map = {step.label: step.status for step in steps}
    return KycStatusResponse(status=status_map, steps=steps)


# ---------------------------------------------------------------------------
# FastAPI App & Routes
# ---------------------------------------------------------------------------

app = create_app(
    service_name=SERVICE_NAME,
    title=SERVICE_TITLE,
    port=SERVICE_PORT,
)


@app.post("/public/auth/otp/request", response_model=OtpRequestResponse, tags=["auth-kyc"])
def request_otp(body: OtpRequestBody) -> OtpRequestResponse:
    """Request a 6-digit login OTP for a Thai mobile number (demo: 0812345678 / 123456)."""
    _ensure_tables()
    ref = f"REF-{random.randint(1000, 9999)}"
    expires_at = int(time.time()) + OTP_TTL_SECONDS
    with db_session() as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO otp_challenges (phone, ref, otp_code, verified, expires_at, created_at)
            VALUES (?, ?, ?, 0, ?, ?)
            """,
            (body.phone, ref, DEMO_OTP, expires_at, utc_now_iso()),
        )
    return OtpRequestResponse(ref=ref, phone=body.phone, expires_in=OTP_TTL_SECONDS)


@app.post("/public/auth/otp/verify", response_model=OtpVerifyResponse, tags=["auth-kyc"])
def verify_otp(body: OtpVerifyBody) -> OtpVerifyResponse:
    """Verify a previously requested 6-digit OTP (demo OTP: 123456)."""
    _ensure_tables()
    with db_session() as conn:
        row = conn.execute(
            "SELECT phone, otp_code, expires_at FROM otp_challenges WHERE phone = ?",
            (body.phone,),
        ).fetchone()
        if row is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Request an OTP first before verifying",
            )
        if int(row["expires_at"]) < int(time.time()):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="OTP has expired; please request a new OTP",
            )
        if body.otp != str(row["otp_code"]):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Incorrect OTP (demo OTP is {DEMO_OTP})",
            )
        conn.execute(
            "UPDATE otp_challenges SET verified = 1 WHERE phone = ?",
            (body.phone,),
        )
    return OtpVerifyResponse(verified=True, phone=body.phone)


@app.post("/public/auth/demo-login", response_model=AuthTokenResponse, tags=["auth-kyc"])
def demo_login() -> AuthTokenResponse:
    """One-click demo account login for Somchai Jaidee."""
    _ensure_tables()
    user = _get_user_by_id(DEMO_USER_ID)
    with db_session() as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO otp_challenges (phone, ref, otp_code, verified, expires_at, created_at)
            VALUES (?, ?, ?, 1, ?, ?)
            """,
            (user.phone, "REF-DEMO", DEMO_OTP, int(time.time()) + OTP_TTL_SECONDS, utc_now_iso()),
        )
    token = issue_token(
        user_id=user.id,
        phone=user.phone,
        customer_name=user.customer_name,
    )
    return AuthTokenResponse(access_token=token, token_type="bearer", user=user)


@app.post("/protect/auth/pin/verify", response_model=AuthTokenResponse, tags=["auth-kyc"])
def verify_pin(body: PinVerifyBody) -> AuthTokenResponse:
    """Verify 6-digit PIN (demo PIN: 123456) and issue a signed session token."""
    _ensure_tables()
    phone = body.phone or DEMO_PHONE

    with db_session() as conn:
        challenge = conn.execute(
            "SELECT verified FROM otp_challenges WHERE phone = ?",
            (phone,),
        ).fetchone()
        if challenge is not None and not bool(challenge["verified"]):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Verify OTP first before entering PIN",
            )

    if body.pin != DEMO_PIN:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Incorrect PIN (demo PIN is {DEMO_PIN})",
        )

    user = _get_or_create_user_by_phone(phone)
    token = issue_token(
        user_id=user.id,
        phone=user.phone,
        customer_name=user.customer_name,
    )
    return AuthTokenResponse(access_token=token, token_type="bearer", user=user)


@app.post("/protect/auth/signout", response_model=SignOutResponse, tags=["auth-kyc"])
def sign_out(user: AuthContext = Depends(get_current_user)) -> SignOutResponse:
    """Revoke the current bearer token and clear pending OTP challenges."""
    _ensure_tables()
    revoke_token(user.token)
    with db_session() as conn:
        conn.execute("DELETE FROM otp_challenges WHERE phone = ?", (user.phone,))
    return SignOutResponse(
        signed_out=True,
        revoked=user.token != DEMO_TOKEN,
        user_id=user.user_id,
    )


@app.get("/protect/auth/session", response_model=SessionResponse, tags=["auth-kyc"])
def get_session(user: AuthContext = Depends(get_current_user)) -> SessionResponse:
    """Inspect the current authenticated session."""
    profile = _get_user_by_id(user.user_id)
    return SessionResponse(
        authenticated=True,
        is_demo=user.is_demo,
        user_id=profile.id,
        phone=profile.phone,
        customer_name=profile.customer_name,
        user=profile,
    )


@app.get("/secure/profile", response_model=UserProfile, tags=["auth-kyc"])
def get_profile(user: AuthContext = Depends(get_current_user)) -> UserProfile:
    """Return the authenticated customer profile."""
    return _get_user_by_id(user.user_id)


@app.patch("/secure/profile/preferences", response_model=UserProfile, tags=["auth-kyc"])
def update_preferences(
    body: PreferencesUpdateBody,
    user: AuthContext = Depends(get_current_user),
) -> UserProfile:
    """Update customer language (th/en) and/or biometric sign-in preference."""
    _ensure_tables()
    if body.language is None and body.biometric_enabled is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Provide at least one preference to update (language or biometric_enabled)",
        )

    updates: List[str] = []
    params: List[object] = []
    if body.language is not None:
        updates.append("language = ?")
        params.append(body.language)
    if body.biometric_enabled is not None:
        updates.append("biometric_enabled = ?")
        params.append(1 if body.biometric_enabled else 0)
    params.append(user.user_id)

    with db_session() as conn:
        cur = conn.execute(
            f"UPDATE users SET {', '.join(updates)} WHERE id = ?",
            tuple(params),
        )
        if cur.rowcount == 0:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Customer profile '{user.user_id}' not found",
            )
    return _get_user_by_id(user.user_id)


@app.get("/secure/kyc/status", response_model=KycStatusResponse, tags=["auth-kyc"])
def get_kyc_status(user: AuthContext = Depends(get_current_user)) -> KycStatusResponse:
    """Return KYC / NDID verification status map and document step details."""
    return _load_kyc_status(user.user_id)


@app.post("/secure/kyc/steps/{step_id}", response_model=KycStatusResponse, tags=["auth-kyc"])
def update_kyc_step(
    step_id: str,
    body: KycStepUpdateBody,
    user: AuthContext = Depends(get_current_user),
) -> KycStatusResponse:
    """Submit or update a KYC verification step and recompute overall verification status."""
    _ensure_tables()
    now = utc_now_iso()
    scoped_id = f"{user.user_id}:{step_id}"

    with db_session() as conn:
        row = conn.execute(
            "SELECT id FROM kyc_steps WHERE user_id = ? AND (id = ? OR id = ?)",
            (user.user_id, step_id, scoped_id),
        ).fetchone()
        if row is None:
            valid_rows = conn.execute(
                "SELECT id FROM kyc_steps WHERE user_id = ?",
                (user.user_id,),
            ).fetchall()
            valid_ids = sorted(_normalize_step_id(str(r["id"]), user.user_id) for r in valid_rows)
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Unknown KYC step '{step_id}'. Valid steps: {', '.join(valid_ids)}",
            )

        conn.execute(
            "UPDATE kyc_steps SET status = ?, updated_at = ? WHERE id = ? AND user_id = ?",
            (body.status, now, str(row["id"]), user.user_id),
        )

        all_steps = conn.execute(
            "SELECT id, status FROM kyc_steps WHERE user_id = ?",
            (user.user_id,),
        ).fetchall()
        step_status_by_id = {
            _normalize_step_id(str(r["id"]), user.user_id): str(r["status"]).strip().lower()
            for r in all_steps
        }
        core_verified = all(
            step_status_by_id.get(core_id) == "verified"
            for core_id in _CORE_VERIFICATION_STEPS
        )
        conn.execute(
            "UPDATE users SET kyc_verified = ? WHERE id = ?",
            (1 if core_verified else 0, user.user_id),
        )

    return _load_kyc_status(user.user_id)
