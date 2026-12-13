"""Thread-safe SQLite persistence and shared core schema for K+ Invest services."""

from __future__ import annotations

import json
import os
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator, Optional, Union

_LOCK = threading.RLock()

DEMO_USER_ID = "user-demo-001"

CORE_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    phone TEXT NOT NULL UNIQUE,
    customer_name TEXT NOT NULL,
    email TEXT NOT NULL DEFAULT 'somchai.j@kinvest.th',
    language TEXT NOT NULL DEFAULT 'th',
    biometric_enabled INTEGER NOT NULL DEFAULT 1,
    insurance_active INTEGER NOT NULL DEFAULT 1,
    points INTEGER NOT NULL DEFAULT 120,
    kyc_verified INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS kyc_steps (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    label TEXT NOT NULL,
    status TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS wallets (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    account_type TEXT NOT NULL,
    account_no TEXT NOT NULL,
    currency TEXT NOT NULL,
    balance REAL NOT NULL DEFAULT 0.0,
    interest_rate_pa REAL NOT NULL DEFAULT 0.0,
    accrued_interest REAL NOT NULL DEFAULT 0.0,
    updated_at TEXT NOT NULL,
    UNIQUE(user_id, account_type, currency)
);

CREATE TABLE IF NOT EXISTS holdings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id TEXT NOT NULL,
    symbol TEXT NOT NULL,
    market TEXT NOT NULL,
    currency TEXT NOT NULL,
    qty REAL NOT NULL,
    cost REAL NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(user_id, symbol)
);

CREATE TABLE IF NOT EXISTS orders (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    symbol TEXT NOT NULL,
    market TEXT NOT NULL,
    side TEXT NOT NULL,
    order_type TEXT NOT NULL DEFAULT 'MARKET',
    qty REAL NOT NULL,
    price REAL NOT NULL,
    amount REAL NOT NULL,
    currency TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'FILLED',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS transactions (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    title TEXT NOT NULL,
    account TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT 'GENERAL',
    amount REAL NOT NULL,
    currency TEXT NOT NULL,
    ref_code TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS dca_plans (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    symbol TEXT NOT NULL,
    amount_thb REAL NOT NULL,
    day_of_month INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'ACTIVE',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS gold_redemptions (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    grams REAL NOT NULL,
    partner TEXT NOT NULL,
    branch TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'PENDING',
    ref_code TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS card_controls (
    user_id TEXT PRIMARY KEY,
    masked_number TEXT NOT NULL,
    network TEXT NOT NULL DEFAULT 'Mastercard',
    product TEXT NOT NULL DEFAULT 'K Global Debit',
    frozen INTEGER NOT NULL DEFAULT 0,
    daily_limit_thb REAL NOT NULL DEFAULT 50000.0,
    online_enabled INTEGER NOT NULL DEFAULT 1,
    overseas_enabled INTEGER NOT NULL DEFAULT 1,
    contactless_enabled INTEGER NOT NULL DEFAULT 1,
    fcd_usd_auto_spend INTEGER NOT NULL DEFAULT 1,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS missions (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    title TEXT NOT NULL,
    reward INTEGER NOT NULL,
    done INTEGER NOT NULL DEFAULT 0,
    claimed INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS gurus (
    id TEXT PRIMARY KEY,
    owner TEXT NOT NULL,
    title TEXT NOT NULL,
    ytd REAL NOT NULL,
    top_picks_json TEXT NOT NULL,
    followers INTEGER NOT NULL,
    following INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS watchlist (
    user_id TEXT NOT NULL,
    symbol TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (user_id, symbol)
);

CREATE TABLE IF NOT EXISTS revoked_tokens (
    token TEXT PRIMARY KEY,
    revoked_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    at TEXT NOT NULL,
    service TEXT NOT NULL,
    method TEXT NOT NULL,
    path TEXT NOT NULL,
    status INTEGER NOT NULL,
    duration_ms REAL NOT NULL DEFAULT 0.0
);
"""


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def resolve_db_path(db_path: Optional[Union[Path, str]] = None) -> Path:
    """Resolve SQLite database path: explicit > KINVEST_DB_PATH > /data/kinvest.db > ./data/kinvest.db."""
    if db_path is not None:
        return Path(db_path)
    env_path = os.getenv("KINVEST_DB_PATH")
    if env_path:
        return Path(env_path)
    data_dir = Path("/data")
    if data_dir.is_dir() and os.access(data_dir, os.W_OK):
        return data_dir / "kinvest.db"
    return Path("./data/kinvest.db")


def get_connection(db_path: Optional[Union[Path, str]] = None) -> sqlite3.Connection:
    """Open a configured SQLite connection with WAL mode and Row factory."""
    resolved = resolve_db_path(db_path)
    resolved.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(resolved), timeout=10.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA busy_timeout = 5000")
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


@contextmanager
def db_session(db_path: Optional[Union[Path, str]] = None) -> Iterator[sqlite3.Connection]:
    """Thread-safe SQLite transaction context manager."""
    with _LOCK:
        conn = get_connection(db_path)
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()


def init_db(db_path: Optional[Union[Path, str]] = None) -> Path:
    """Create shared core tables and seed K+ Invest demo data idempotently."""
    resolved = resolve_db_path(db_path)
    now = utc_now_iso()
    with db_session(resolved) as conn:
        conn.executescript(CORE_SCHEMA_SQL)

        existing = conn.execute(
            "SELECT id FROM users WHERE id = ?", (DEMO_USER_ID,)
        ).fetchone()
        if existing is not None:
            return resolved

        conn.execute(
            """
            INSERT INTO users (id, phone, customer_name, email, language, biometric_enabled, insurance_active, points, kyc_verified, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                DEMO_USER_ID,
                "0812345678",
                "Somchai Jaidee",
                "somchai.j@kinvest.th",
                "th",
                1,
                1,
                120,
                1,
                now,
            ),
        )

        kyc_seed = [
            ("ndid", "NDID identity", "Verified"),
            ("dopa", "DOPA ID-card check", "Verified"),
            ("liveness", "Face liveness", "Verified"),
            ("suitability", "Suitability test", "Level 4 - Moderately high"),
            ("fx_risk", "FX risk acceptance", "Accepted"),
            ("us_w8ben", "US account (Alpaca W-8BEN)", "Active"),
        ]
        conn.executemany(
            "INSERT OR IGNORE INTO kyc_steps (id, user_id, label, status, updated_at) VALUES (?, ?, ?, ?, ?)",
            [(sid, DEMO_USER_ID, label, status, now) for sid, label, status in kyc_seed],
        )

        wallets_seed = [
            ("save-thb", "SAVE", "123-4-56789-0", "THB", 125430.50, 1.5, 82.14),
            ("fcd-usd", "FCD", "800-1-23456-7", "USD", 1250.00, 0.25, 0.0),
            ("fcd-jpy", "FCD", "800-1-23456-8", "JPY", 0.0, 0.0, 0.0),
            ("fcd-eur", "FCD", "800-1-23456-9", "EUR", 0.0, 0.0, 0.0),
            ("fcd-gbp", "FCD", "800-1-23457-0", "GBP", 0.0, 0.0, 0.0),
            ("fcd-sgd", "FCD", "800-1-23457-1", "SGD", 0.0, 0.0, 0.0),
        ]
        conn.executemany(
            """
            INSERT OR IGNORE INTO wallets
            (id, user_id, account_type, account_no, currency, balance, interest_rate_pa, accrued_interest, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (wid, DEMO_USER_ID, atype, ano, ccy, bal, rate, accr, now)
                for wid, atype, ano, ccy, bal, rate, accr in wallets_seed
            ],
        )

        holdings_seed = [
            ("AAPL", "US", "USD", 2.5, 520.0),
            ("NVDA", "US", "USD", 4.0, 480.0),
            ("PTT", "TH", "THB", 300.0, 9900.0),
            ("K-USA-A", "FUND", "THB", 820.5, 14000.0),
            ("GOLD", "GOLD", "THB", 3.25, 9701.25),
        ]
        conn.executemany(
            """
            INSERT OR IGNORE INTO holdings (user_id, symbol, market, currency, qty, cost, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (DEMO_USER_ID, sym, mkt, ccy, qty, cost, now)
                for sym, mkt, ccy, qty, cost in holdings_seed
            ],
        )

        txns_seed = [
            ("txn-seed-1", "Salary - ACME Co.", "SAVE", "INCOME", 45000.0, "THB", "SAL-202612"),
            ("txn-seed-2", "Starbucks Siam", "CARD", "FOOD", -165.0, "THB", "CRD-8841"),
            ("txn-seed-3", "Interest", "SAVE", "INTEREST", 82.14, "THB", "INT-202612"),
        ]
        conn.executemany(
            """
            INSERT OR IGNORE INTO transactions
            (id, user_id, title, account, category, amount, currency, ref_code, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (tid, DEMO_USER_ID, title, acct, cat, amt, ccy, ref, now)
                for tid, title, acct, cat, amt, ccy, ref in txns_seed
            ],
        )

        conn.execute(
            """
            INSERT OR IGNORE INTO dca_plans (id, user_id, symbol, amount_thb, day_of_month, status, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            ("dca-seed-1", DEMO_USER_ID, "K-USA-A", 2000.0, 25, "ACTIVE", now),
        )

        conn.execute(
            """
            INSERT OR IGNORE INTO card_controls
            (user_id, masked_number, network, product, frozen, daily_limit_thb, online_enabled, overseas_enabled, contactless_enabled, fcd_usd_auto_spend, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                DEMO_USER_ID,
                "5412 75** **** 4821",
                "Mastercard",
                "K Global Debit",
                0,
                50000.0,
                1,
                1,
                1,
                1,
                now,
            ),
        )

        missions_seed = [
            ("m1", "Complete KYC", 50, 1, 0),
            ("m2", "Place your first US stock order", 100, 0, 0),
            ("m3", "Set up a DCA plan", 80, 1, 0),
            ("m4", "Buy gold", 60, 0, 0),
        ]
        conn.executemany(
            "INSERT OR IGNORE INTO missions (id, user_id, title, reward, done, claimed) VALUES (?, ?, ?, ?, ?, ?)",
            [(mid, DEMO_USER_ID, title, reward, done, claimed) for mid, title, reward, done, claimed in missions_seed],
        )

        gurus_seed = [
            ("g1", "Dr. Niwes", "Dividend Kings", 14.2, ["PTT", "KBANK", "CPALL"], 18234, 0),
            ("g2", "TechMom", "AI Leaders", 38.7, ["NVDA", "MSFT", "AAPL"], 9421, 0),
            ("g3", "Lazy Investor", "Just S&P 500", 22.1, ["VOO"], 30551, 0),
        ]
        conn.executemany(
            """
            INSERT OR IGNORE INTO gurus (id, owner, title, ytd, top_picks_json, followers, following)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (gid, owner, title, ytd, json.dumps(top), followers, following)
                for gid, owner, title, ytd, top, followers, following in gurus_seed
            ],
        )

        for sym in ("NVDA", "AAPL", "TSLA", "KBANK"):
            conn.execute(
                "INSERT OR IGNORE INTO watchlist (user_id, symbol, created_at) VALUES (?, ?, ?)",
                (DEMO_USER_ID, sym, now),
            )

    return resolved


def log_audit(
    service: str,
    method: str,
    path: str,
    status: int,
    duration_ms: float = 0.0,
    db_path: Optional[Union[Path, str]] = None,
) -> None:
    """Persist an API request entry into audit_logs."""
    try:
        with db_session(db_path) as conn:
            conn.execute(
                """
                INSERT INTO audit_logs (at, service, method, path, status, duration_ms)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (utc_now_iso(), service, method, path, int(status), round(duration_ms, 2)),
            )
    except Exception:
        # Never fail a user request because of audit logging.
        pass
