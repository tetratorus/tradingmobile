"""K Global Debit Card Controls Service (port 8007).

Route prefix: /secure/card
Provides K Global Debit Mastercard state, instant freeze/unfreeze,
daily spending limit adjustment, online/overseas/contactless and FCD USD
auto-spend controls, card spend simulation, and paginated transaction history.
"""

from __future__ import annotations

import math
import sqlite3
import sys
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import AsyncIterator, Literal, Optional

from fastapi import Depends, HTTPException, Query, status
from pydantic import BaseModel, Field, field_validator

# Ensure repo root is importable when launched via `uvicorn main:app` from this directory.
_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from backend.shared.auth import AuthContext, get_current_user
from backend.shared.db import DEMO_USER_ID, db_session, init_db, utc_now_iso
from backend.shared.http_app import create_app

SERVICE_NAME = "cards"
SERVICE_TITLE = "K Global Debit Card Controls Service"
SERVICE_PORT = 8007

DEFAULT_MASKED_NUMBER = "5412 75** **** 4821"
DEFAULT_NETWORK = "Mastercard"
DEFAULT_PRODUCT = "K Global Debit"
DEFAULT_DAILY_LIMIT_THB = 50000.0
MAX_DAILY_LIMIT_THB = 500000.0
FALLBACK_USD_THB_RATE = 34.25

SEED_CARD_TRANSACTIONS = [
    ("txn-card-1", "Apple Store Online (FCD USD)", "SHOPPING", -19.99, "USD", "CRD-9012", 6),
    ("txn-card-2", "GrabFood Bangkok", "FOOD", -285.0, "THB", "CRD-9008", 18),
    ("txn-card-3", "Netflix.com", "SUBSCRIPTION", -15.49, "USD", "CRD-8994", 36),
    ("txn-card-4", "BTS Skytrain Contactless", "TRANSPORT", -47.0, "THB", "CRD-8971", 52),
    ("txn-card-5", "Gourmet Market Paragon", "GROCERIES", -1420.5, "THB", "CRD-8950", 78),
    ("txn-card-6", "Agoda Tokyo Hotel (FCD USD)", "TRAVEL", -185.0, "USD", "CRD-8912", 110),
    ("txn-card-7", "7-Eleven Asok", "CONVENIENCE", -92.0, "THB", "CRD-8883", 140),
]


# ---------------------------------------------------------------------------
# Pydantic schemas
# ---------------------------------------------------------------------------


class CardState(BaseModel):
    masked_number: str = Field(..., examples=[DEFAULT_MASKED_NUMBER])
    network: str = Field(..., examples=[DEFAULT_NETWORK])
    product: str = Field(..., examples=[DEFAULT_PRODUCT])
    frozen: bool
    daily_limit_thb: float = Field(..., ge=0.0, examples=[DEFAULT_DAILY_LIMIT_THB])
    online_enabled: bool
    overseas_enabled: bool
    contactless_enabled: bool
    fcd_usd_auto_spend: bool
    fcd_usd_balance: float = Field(default=0.0, ge=0.0)
    fcd_usd_account_no: Optional[str] = None
    updated_at: Optional[str] = None


class FreezeCardRequest(BaseModel):
    frozen: bool


class UpdateLimitRequest(BaseModel):
    daily_limit_thb: float = Field(
        ...,
        ge=0.0,
        le=MAX_DAILY_LIMIT_THB,
        description=f"Daily spending limit in THB (0 to {MAX_DAILY_LIMIT_THB:,.0f} THB).",
    )

    @field_validator("daily_limit_thb")
    @classmethod
    def validate_finite_limit(cls, value: float) -> float:
        if not math.isfinite(value):
            raise ValueError("daily_limit_thb must be a finite number")
        return round(float(value), 2)


class UpdateControlsRequest(BaseModel):
    online_enabled: Optional[bool] = None
    overseas_enabled: Optional[bool] = None
    contactless_enabled: Optional[bool] = None
    fcd_usd_auto_spend: Optional[bool] = None


class CardTransaction(BaseModel):
    id: str
    title: str
    account: Literal["CARD"] = "CARD"
    category: str
    amount: float
    currency: str
    ref_code: Optional[str] = None
    created_at: str


class CardTransactionListResponse(BaseModel):
    items: list[CardTransaction]
    total: int
    limit: int
    offset: int


class CardSpendRequest(BaseModel):
    merchant: str = Field(..., min_length=1, max_length=120)
    amount: float = Field(..., gt=0.0)
    currency: Literal["THB", "USD"] = "THB"
    channel: Literal["POS", "ONLINE", "OVERSEAS", "CONTACTLESS"] = "POS"
    category: str = Field(default="SHOPPING", min_length=1, max_length=40)

    @field_validator("amount")
    @classmethod
    def validate_finite_amount(cls, value: float) -> float:
        if not math.isfinite(value):
            raise ValueError("amount must be a finite number")
        return round(float(value), 2)

    @field_validator("merchant", "category")
    @classmethod
    def strip_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Value must not be blank")
        return cleaned


class CardSpendResponse(BaseModel):
    transaction: CardTransaction
    funding_source: Literal["FCD_USD", "SAVE_THB"]
    charged_amount: float
    charged_currency: Literal["USD", "THB"]
    remaining_wallet_balance: float
    card: CardState


# ---------------------------------------------------------------------------
# Persistence & seeding helpers
# ---------------------------------------------------------------------------


def seed_card_data(conn: sqlite3.Connection) -> None:
    """Idempotently seed realistic K Global Debit card spend history for the demo user."""
    existing = conn.execute(
        "SELECT 1 FROM transactions WHERE id = ?", ("txn-card-1",)
    ).fetchone()
    if existing is not None:
        return

    now = datetime.now(timezone.utc)
    rows = [
        (
            tid,
            DEMO_USER_ID,
            title,
            "CARD",
            category,
            amount,
            currency,
            ref_code,
            (now - timedelta(hours=hours_ago)).isoformat(),
        )
        for tid, title, category, amount, currency, ref_code, hours_ago in SEED_CARD_TRANSACTIONS
    ]
    conn.executemany(
        """
        INSERT OR IGNORE INTO transactions
        (id, user_id, title, account, category, amount, currency, ref_code, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        rows,
    )


def ensure_initialized(user_id: str = DEMO_USER_ID) -> None:
    """Ensure core schema, demo seed, card transactions, and user card row exist."""
    init_db()
    with db_session() as conn:
        seed_card_data(conn)
        row = conn.execute(
            "SELECT user_id FROM card_controls WHERE user_id = ?", (user_id,)
        ).fetchone()
        if row is None:
            conn.execute(
                """
                INSERT INTO card_controls
                (user_id, masked_number, network, product, frozen, daily_limit_thb,
                 online_enabled, overseas_enabled, contactless_enabled, fcd_usd_auto_spend, updated_at)
                VALUES (?, ?, ?, ?, 0, ?, 1, 1, 1, 1, ?)
                """,
                (
                    user_id,
                    DEFAULT_MASKED_NUMBER,
                    DEFAULT_NETWORK,
                    DEFAULT_PRODUCT,
                    DEFAULT_DAILY_LIMIT_THB,
                    utc_now_iso(),
                ),
            )


def _load_card_state(conn: sqlite3.Connection, user_id: str) -> CardState:
    row = conn.execute(
        """
        SELECT masked_number, network, product, frozen, daily_limit_thb,
               online_enabled, overseas_enabled, contactless_enabled,
               fcd_usd_auto_spend, updated_at
        FROM card_controls
        WHERE user_id = ?
        """,
        (user_id,),
    ).fetchone()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Debit card not found for current user.",
        )

    fcd_row = conn.execute(
        """
        SELECT account_no, balance
        FROM wallets
        WHERE user_id = ? AND account_type = 'FCD' AND currency = 'USD'
        """,
        (user_id,),
    ).fetchone()

    return CardState(
        masked_number=str(row["masked_number"]),
        network=str(row["network"]),
        product=str(row["product"]),
        frozen=bool(row["frozen"]),
        daily_limit_thb=round(float(row["daily_limit_thb"]), 2),
        online_enabled=bool(row["online_enabled"]),
        overseas_enabled=bool(row["overseas_enabled"]),
        contactless_enabled=bool(row["contactless_enabled"]),
        fcd_usd_auto_spend=bool(row["fcd_usd_auto_spend"]),
        fcd_usd_balance=round(float(fcd_row["balance"]), 2) if fcd_row else 0.0,
        fcd_usd_account_no=str(fcd_row["account_no"]) if fcd_row else None,
        updated_at=str(row["updated_at"]),
    )


# ---------------------------------------------------------------------------
# FastAPI application
# ---------------------------------------------------------------------------

app = create_app(
    service_name=SERVICE_NAME,
    title=SERVICE_TITLE,
    version="1.0.0",
    port=SERVICE_PORT,
    init_database=True,
)

_base_lifespan = app.router.lifespan_context


@asynccontextmanager
async def _cards_lifespan(fastapi_app) -> AsyncIterator[None]:
    async with _base_lifespan(fastapi_app):
        ensure_initialized(DEMO_USER_ID)
        yield


app.router.lifespan_context = _cards_lifespan


# ---------------------------------------------------------------------------
# Routes (/secure/card)
# ---------------------------------------------------------------------------


@app.get(
    "/secure/card",
    response_model=CardState,
    tags=["cards"],
    summary="Get K Global Debit Card status, daily limit, and spend controls",
)
def get_card_state(user: AuthContext = Depends(get_current_user)) -> CardState:
    ensure_initialized(user.user_id)
    with db_session() as conn:
        return _load_card_state(conn, user.user_id)


@app.post(
    "/secure/card/freeze",
    response_model=CardState,
    tags=["cards"],
    summary="Freeze or unfreeze K Global Debit Card",
)
def freeze_card(
    payload: FreezeCardRequest,
    user: AuthContext = Depends(get_current_user),
) -> CardState:
    ensure_initialized(user.user_id)
    now = utc_now_iso()
    with db_session() as conn:
        conn.execute(
            "UPDATE card_controls SET frozen = ?, updated_at = ? WHERE user_id = ?",
            (1 if payload.frozen else 0, now, user.user_id),
        )
        return _load_card_state(conn, user.user_id)


@app.patch(
    "/secure/card/limit",
    response_model=CardState,
    tags=["cards"],
    summary="Update daily spending limit in THB",
)
def update_daily_limit(
    payload: UpdateLimitRequest,
    user: AuthContext = Depends(get_current_user),
) -> CardState:
    ensure_initialized(user.user_id)
    now = utc_now_iso()
    with db_session() as conn:
        conn.execute(
            "UPDATE card_controls SET daily_limit_thb = ?, updated_at = ? WHERE user_id = ?",
            (payload.daily_limit_thb, now, user.user_id),
        )
        return _load_card_state(conn, user.user_id)


@app.patch(
    "/secure/card/controls",
    response_model=CardState,
    tags=["cards"],
    summary="Toggle online, overseas, contactless, or FCD USD auto-spend controls",
)
def update_card_controls(
    payload: UpdateControlsRequest,
    user: AuthContext = Depends(get_current_user),
) -> CardState:
    updates: dict[str, int] = {}
    if payload.online_enabled is not None:
        updates["online_enabled"] = 1 if payload.online_enabled else 0
    if payload.overseas_enabled is not None:
        updates["overseas_enabled"] = 1 if payload.overseas_enabled else 0
    if payload.contactless_enabled is not None:
        updates["contactless_enabled"] = 1 if payload.contactless_enabled else 0
    if payload.fcd_usd_auto_spend is not None:
        updates["fcd_usd_auto_spend"] = 1 if payload.fcd_usd_auto_spend else 0

    if not updates:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "Provide at least one control to update: "
                "online_enabled, overseas_enabled, contactless_enabled, or fcd_usd_auto_spend."
            ),
        )

    ensure_initialized(user.user_id)
    now = utc_now_iso()
    set_clauses = ", ".join(f"{col} = ?" for col in updates)
    params = [*updates.values(), now, user.user_id]
    with db_session() as conn:
        conn.execute(
            f"UPDATE card_controls SET {set_clauses}, updated_at = ? WHERE user_id = ?",
            params,
        )
        return _load_card_state(conn, user.user_id)


@app.get(
    "/secure/card/transactions",
    response_model=CardTransactionListResponse,
    tags=["cards"],
    summary="List debit card spend transaction history",
)
def list_card_transactions(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    category: Optional[str] = Query(default=None, description="Optional category filter"),
    currency: Optional[str] = Query(default=None, description="Optional currency filter (THB/USD)"),
    user: AuthContext = Depends(get_current_user),
) -> CardTransactionListResponse:
    ensure_initialized(user.user_id)

    where_clauses = ["user_id = ?", "account = 'CARD'"]
    params: list[object] = [user.user_id]

    if category:
        where_clauses.append("UPPER(category) = UPPER(?)")
        params.append(category.strip())
    if currency:
        where_clauses.append("UPPER(currency) = UPPER(?)")
        params.append(currency.strip())

    where_sql = " AND ".join(where_clauses)

    with db_session() as conn:
        total_row = conn.execute(
            f"SELECT COUNT(*) AS cnt FROM transactions WHERE {where_sql}",
            params,
        ).fetchone()
        total = int(total_row["cnt"]) if total_row else 0

        rows = conn.execute(
            f"""
            SELECT id, title, account, category, amount, currency, ref_code, created_at
            FROM transactions
            WHERE {where_sql}
            ORDER BY created_at DESC, id DESC
            LIMIT ? OFFSET ?
            """,
            [*params, limit, offset],
        ).fetchall()

    items = [
        CardTransaction(
            id=str(r["id"]),
            title=str(r["title"]),
            account="CARD",
            category=str(r["category"]),
            amount=round(float(r["amount"]), 2),
            currency=str(r["currency"]),
            ref_code=str(r["ref_code"]) if r["ref_code"] is not None else None,
            created_at=str(r["created_at"]),
        )
        for r in rows
    ]
    return CardTransactionListResponse(
        items=items,
        total=total,
        limit=limit,
        offset=offset,
    )


@app.post(
    "/secure/card/spend",
    response_model=CardSpendResponse,
    tags=["cards"],
    summary="Authorize a simulated K Global Debit Card spend using active controls and FCD USD linkage",
)
def authorize_card_spend(
    payload: CardSpendRequest,
    user: AuthContext = Depends(get_current_user),
) -> CardSpendResponse:
    ensure_initialized(user.user_id)
    now = utc_now_iso()

    with db_session() as conn:
        card = _load_card_state(conn, user.user_id)

        if card.frozen:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Card is currently frozen. Unfreeze your K Global Debit card before spending.",
            )

        if payload.channel == "ONLINE" and not card.online_enabled:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Online card payments are disabled in your card controls.",
            )
        if payload.channel == "OVERSEAS" and not card.overseas_enabled:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Overseas card spending is disabled in your card controls.",
            )
        if payload.channel == "CONTACTLESS" and not card.contactless_enabled:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Contactless tap-to-pay is disabled in your card controls.",
            )

        thb_equivalent = (
            round(payload.amount * FALLBACK_USD_THB_RATE, 2)
            if payload.currency == "USD"
            else payload.amount
        )
        if thb_equivalent > card.daily_limit_thb:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"Transaction of {thb_equivalent:,.2f} THB exceeds daily spending limit "
                    f"of {card.daily_limit_thb:,.2f} THB."
                ),
            )

        funding_source: Literal["FCD_USD", "SAVE_THB"]
        charged_amount: float
        charged_currency: Literal["USD", "THB"]
        remaining_balance: float

        if payload.currency == "USD" and card.fcd_usd_auto_spend:
            fcd_row = conn.execute(
                """
                SELECT id, balance FROM wallets
                WHERE user_id = ? AND account_type = 'FCD' AND currency = 'USD'
                """,
                (user.user_id,),
            ).fetchone()
            fcd_bal = float(fcd_row["balance"]) if fcd_row else 0.0
            if fcd_row and fcd_bal >= payload.amount:
                remaining_balance = round(fcd_bal - payload.amount, 2)
                conn.execute(
                    "UPDATE wallets SET balance = ?, updated_at = ? WHERE id = ?",
                    (remaining_balance, now, fcd_row["id"]),
                )
                funding_source = "FCD_USD"
                charged_amount = payload.amount
                charged_currency = "USD"
            else:
                # Fallback to K Save THB if FCD USD balance is insufficient.
                save_row = conn.execute(
                    """
                    SELECT id, balance FROM wallets
                    WHERE user_id = ? AND account_type = 'SAVE' AND currency = 'THB'
                    """,
                    (user.user_id,),
                ).fetchone()
                save_bal = float(save_row["balance"]) if save_row else 0.0
                if not save_row or save_bal < thb_equivalent:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Insufficient FCD USD and K Save THB balance for this purchase.",
                    )
                remaining_balance = round(save_bal - thb_equivalent, 2)
                conn.execute(
                    "UPDATE wallets SET balance = ?, updated_at = ? WHERE id = ?",
                    (remaining_balance, now, save_row["id"]),
                )
                funding_source = "SAVE_THB"
                charged_amount = thb_equivalent
                charged_currency = "THB"
        else:
            save_row = conn.execute(
                """
                SELECT id, balance FROM wallets
                WHERE user_id = ? AND account_type = 'SAVE' AND currency = 'THB'
                """,
                (user.user_id,),
            ).fetchone()
            save_bal = float(save_row["balance"]) if save_row else 0.0
            if not save_row or save_bal < thb_equivalent:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Insufficient K Save THB balance for this card purchase.",
                )
            remaining_balance = round(save_bal - thb_equivalent, 2)
            conn.execute(
                "UPDATE wallets SET balance = ?, updated_at = ? WHERE id = ?",
                (remaining_balance, now, save_row["id"]),
            )
            funding_source = "SAVE_THB"
            charged_amount = thb_equivalent
            charged_currency = "THB"

        txn_id = f"txn-card-{uuid.uuid4().hex[:10]}"
        ref_code = f"CRD-{uuid.uuid4().hex[:4].upper()}"
        conn.execute(
            """
            INSERT INTO transactions
            (id, user_id, title, account, category, amount, currency, ref_code, created_at)
            VALUES (?, ?, ?, 'CARD', ?, ?, ?, ?, ?)
            """,
            (
                txn_id,
                user.user_id,
                payload.merchant,
                payload.category.upper(),
                -charged_amount,
                charged_currency,
                ref_code,
                now,
            ),
        )

        updated_card = _load_card_state(conn, user.user_id)
        txn = CardTransaction(
            id=txn_id,
            title=payload.merchant,
            account="CARD",
            category=payload.category.upper(),
            amount=-charged_amount,
            currency=charged_currency,
            ref_code=ref_code,
            created_at=now,
        )
        return CardSpendResponse(
            transaction=txn,
            funding_source=funding_source,
            charged_amount=charged_amount,
            charged_currency=charged_currency,
            remaining_wallet_balance=remaining_balance,
            card=updated_card,
        )


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "backend.services.cards.main:app",
        host="0.0.0.0",
        port=SERVICE_PORT,
        reload=False,
    )
