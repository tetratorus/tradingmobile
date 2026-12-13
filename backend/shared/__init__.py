"""Shared utilities for K+ Invest microservices."""

from __future__ import annotations

from backend.shared.db import (
    DEMO_USER_ID,
    db_session,
    get_connection,
    init_db,
    log_audit,
    resolve_db_path,
    utc_now_iso,
)

__all__ = [
    "DEMO_USER_ID",
    "db_session",
    "get_connection",
    "init_db",
    "log_audit",
    "resolve_db_path",
    "utc_now_iso",
]

try:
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
        verify_token,
    )
    from backend.shared.http_app import create_app

    __all__ += [
        "DEMO_CUSTOMER_NAME",
        "DEMO_OTP",
        "DEMO_PHONE",
        "DEMO_PIN",
        "DEMO_TOKEN",
        "AuthContext",
        "create_app",
        "get_current_user",
        "issue_token",
        "revoke_token",
        "verify_token",
    ]
except ImportError:
    # Allows `import backend.shared` before FastAPI dependencies are installed.
    pass
