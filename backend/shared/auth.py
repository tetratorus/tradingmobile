"""Mock JWT / Bearer header auth helper supporting demo tokens and unauthenticated demo mode."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import time
from dataclasses import dataclass
from typing import Optional

from fastapi import Header, HTTPException, status

from backend.shared.db import DEMO_USER_ID, db_session, utc_now_iso

DEMO_PHONE = "0812345678"
DEMO_OTP = "123456"
DEMO_PIN = "123456"
DEMO_CUSTOMER_NAME = "Somchai Jaidee"
DEMO_TOKEN = "demo-kinvest-token"

_SECRET = os.getenv("KINVEST_JWT_SECRET", "kinvest-demo-secret-key").encode("utf-8")


@dataclass(frozen=True)
class AuthContext:
    user_id: str = DEMO_USER_ID
    phone: str = DEMO_PHONE
    customer_name: str = DEMO_CUSTOMER_NAME
    token: str = DEMO_TOKEN
    is_demo: bool = True


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(data: str) -> bytes:
    padding = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(data + padding)


def issue_token(
    user_id: str = DEMO_USER_ID,
    phone: str = DEMO_PHONE,
    customer_name: str = DEMO_CUSTOMER_NAME,
    ttl_seconds: int = 86400 * 7,
) -> str:
    """Issue a compact HMAC-SHA256 signed JWT-like demo token."""
    header = _b64url_encode(json.dumps({"alg": "HS256", "typ": "JWT"}).encode("utf-8"))
    now = int(time.time())
    payload_obj = {
        "sub": user_id,
        "phone": phone,
        "name": customer_name,
        "iat": now,
        "exp": now + ttl_seconds,
    }
    payload = _b64url_encode(json.dumps(payload_obj, separators=(",", ":")).encode("utf-8"))
    signing_input = f"{header}.{payload}".encode("ascii")
    sig = _b64url_encode(hmac.new(_SECRET, signing_input, hashlib.sha256).digest())
    return f"{header}.{payload}.{sig}"


def revoke_token(token: str) -> None:
    """Record a token as revoked in SQLite."""
    if not token or token == DEMO_TOKEN:
        return
    with db_session() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO revoked_tokens (token, revoked_at) VALUES (?, ?)",
            (token, utc_now_iso()),
        )


def is_token_revoked(token: str) -> bool:
    """Check whether a token has been revoked."""
    try:
        with db_session() as conn:
            row = conn.execute(
                "SELECT 1 FROM revoked_tokens WHERE token = ?", (token,)
            ).fetchone()
            return row is not None
    except Exception:
        return False


def verify_token(token: str) -> Optional[AuthContext]:
    """Validate a demo or signed token and return its AuthContext, or None if invalid."""
    if token == DEMO_TOKEN:
        return AuthContext(token=DEMO_TOKEN, is_demo=True)

    if is_token_revoked(token):
        return None

    parts = token.split(".")
    if len(parts) != 3:
        return None

    header_b64, payload_b64, sig_b64 = parts
    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    expected_sig = _b64url_encode(hmac.new(_SECRET, signing_input, hashlib.sha256).digest())
    if not hmac.compare_digest(sig_b64, expected_sig):
        return None

    try:
        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
    except Exception:
        return None

    if int(payload.get("exp", 0)) < int(time.time()):
        return None

    return AuthContext(
        user_id=str(payload.get("sub", DEMO_USER_ID)),
        phone=str(payload.get("phone", DEMO_PHONE)),
        customer_name=str(payload.get("name", DEMO_CUSTOMER_NAME)),
        token=token,
        is_demo=False,
    )


def _require_auth_enabled() -> bool:
    return os.getenv("KINVEST_REQUIRE_AUTH", "false").strip().lower() in ("1", "true", "yes")


def get_current_user(
    authorization: Optional[str] = Header(default=None),
) -> AuthContext:
    """FastAPI dependency accepting Bearer tokens or unauthenticated demo mode."""
    if not authorization:
        if _require_auth_enabled():
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Missing Authorization header",
            )
        return AuthContext()

    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authorization header must be 'Bearer <token>'",
        )

    ctx = verify_token(token.strip())
    if ctx is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid, expired, or revoked token",
        )
    return ctx
