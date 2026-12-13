"""K+ Invest Cash Savings & Transfers Service (port 8002).

Owns `/secure/save` and `/secure/transfer` endpoints:
- K Save THB savings account (seed balance 125,430.50 THB, 1.5% p.a. accrued interest)
- Deposit & withdraw with balance validation
- PromptPay & Thai interbank transfers (KBANK, SCB, BBL, KTB, KKP)
- Paginated Thai transaction history with account & category filters
"""

import math
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from typing import AsyncIterator, Literal, Optional

from fastapi import Depends, HTTPException, Query, status
from pydantic import BaseModel, Field, field_validator

from backend.shared import (
    DEMO_USER_ID,
    AuthContext,
    create_app,
    db_session,
    get_current_user,
    init_db,
    utc_now_iso,
)

SERVICE_NAME = "cash-transfer"
SERVICE_PORT = 8002

AccountType = Literal["SAVE", "FCD", "CARD", "INVEST"]
BankCode = Literal["KBANK", "SCB", "BBL", "KTB", "KKP", "PromptPay"]

SUPPORTED_BANKS: list[dict] = [
    {
        "code": "KBANK",
        "name": "Kasikornbank",
        "name_th": "ธนาคารกสิกรไทย",
        "bank_code": "004",
        "fee_thb": 0.0,
        "supports_instant": True,
        "id_format": "10-digit account number (e.g. 123-4-56789-0)",
    },
    {
        "code": "SCB",
        "name": "Siam Commercial Bank",
        "name_th": "ธนาคารไทยพาณิชย์",
        "bank_code": "014",
        "fee_thb": 0.0,
        "supports_instant": True,
        "id_format": "10-digit account number (e.g. 014-2-99881-2)",
    },
    {
        "code": "BBL",
        "name": "Bangkok Bank",
        "name_th": "ธนาคารกรุงเทพ",
        "bank_code": "002",
        "fee_thb": 0.0,
        "supports_instant": True,
        "id_format": "10-digit account number (e.g. 101-8-44552-1)",
    },
    {
        "code": "KTB",
        "name": "Krungthai Bank",
        "name_th": "ธนาคารกรุงไทย",
        "bank_code": "006",
        "fee_thb": 0.0,
        "supports_instant": True,
        "id_format": "10-digit account number (e.g. 006-1-77234-9)",
    },
    {
        "code": "KKP",
        "name": "Kiatnakin Phatra Bank",
        "name_th": "ธนาคารเกียรตินาคินภัทร",
        "bank_code": "069",
        "fee_thb": 0.0,
        "supports_instant": True,
        "id_format": "10-digit account number (e.g. 069-3-11223-4)",
    },
    {
        "code": "PromptPay",
        "name": "PromptPay",
        "name_th": "พร้อมเพย์",
        "bank_code": "PP",
        "fee_thb": 0.0,
        "supports_instant": True,
        "id_format": "10-digit Thai mobile number or 13-digit National ID",
    },
]

_SEED_EXTRA_TRANSACTIONS: list[tuple[str, str, str, str, float, str, str, int]] = [
    # (id, title, account, category, amount, currency, ref_code, days_ago)
    ("txn-ct-01", "PromptPay to Somying Srisuk (089-123-4567)", "SAVE", "TRANSFER", -1500.00, "THB", "PP-2026121201", 1),
    ("txn-ct-02", "GrabFood - Pad Kra Pao", "CARD", "FOOD", -185.00, "THB", "CRD-9012", 2),
    ("txn-ct-03", "BTS Rabbit Top-up", "SAVE", "TRANSPORT", -500.00, "THB", "TRN-20261210", 3),
    ("txn-ct-04", "MEA Electricity Bill (การไฟฟ้านครหลวง)", "SAVE", "UTILITIES", -2340.50, "THB", "UTL-88219", 4),
    ("txn-ct-05", "7-Eleven Sukhumvit 24", "CARD", "SHOPPING", -128.00, "THB", "CRD-8955", 5),
    ("txn-ct-06", "Transfer to SCB 014-2-99881-2 (Condo Rent)", "SAVE", "TRANSFER", -18500.00, "THB", "TRF-20261207", 6),
    ("txn-ct-07", "Top-up from BBL 101-8-44552-1", "SAVE", "DEPOSIT", 20000.00, "THB", "DEP-20261206", 7),
    ("txn-ct-08", "AIS Fibre Monthly", "SAVE", "UTILITIES", -799.00, "THB", "UTL-77102", 8),
    ("txn-ct-09", "PromptPay - MK Restaurants Siam", "SAVE", "FOOD", -890.00, "THB", "PP-2026120409", 9),
    ("txn-ct-10", "K-USA-A Monthly DCA", "INVEST", "INVESTMENT", -2000.00, "THB", "DCA-20261203", 10),
    ("txn-ct-11", "ATM Withdrawal - Siam Paragon", "SAVE", "WITHDRAWAL", -3000.00, "THB", "WDR-20261202", 11),
    ("txn-ct-12", "Central World Uniqlo", "CARD", "SHOPPING", -1490.00, "THB", "CRD-8703", 12),
    ("txn-ct-13", "Dividend - PTT PCL", "SAVE", "INCOME", 600.00, "THB", "DIV-PTT2026", 14),
    ("txn-ct-14", "Buy USD @ 34.25", "FCD", "FX", 200.00, "USD", "FX-20261128", 15),
    ("txn-ct-15", "Transfer to KTB 006-1-77234-9", "SAVE", "TRANSFER", -4200.00, "THB", "TRF-20261125", 18),
]


def seed_cash_transfer_data() -> None:
    """Idempotently ensure core schema and rich Thai transaction history exist."""
    init_db()
    base_time = datetime.now(timezone.utc)
    with db_session() as conn:
        existing = conn.execute(
            "SELECT 1 FROM transactions WHERE id = ?", ("txn-ct-01",)
        ).fetchone()
        if existing is not None:
            return
        conn.executemany(
            """
            INSERT OR IGNORE INTO transactions
            (id, user_id, title, account, category, amount, currency, ref_code, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    tid,
                    DEMO_USER_ID,
                    title,
                    acct,
                    cat,
                    amt,
                    ccy,
                    ref,
                    (base_time - timedelta(days=days_ago)).isoformat(),
                )
                for tid, title, acct, cat, amt, ccy, ref, days_ago in _SEED_EXTRA_TRANSACTIONS
            ],
        )


def _ensure_save_wallet(conn, user_id: str):
    """Fetch or create a K Save THB wallet row for the user."""
    row = conn.execute(
        """
        SELECT id, account_no, currency, balance, interest_rate_pa, accrued_interest, updated_at
        FROM wallets
        WHERE user_id = ? AND account_type = 'SAVE' AND currency = 'THB'
        """,
        (user_id,),
    ).fetchone()
    if row is not None:
        return row

    now = utc_now_iso()
    wallet_id = f"save-thb-{user_id}"
    account_no = "123-4-56789-0" if user_id == DEMO_USER_ID else f"123-4-{uuid.uuid4().int % 100000:05d}-0"
    conn.execute(
        """
        INSERT INTO wallets
        (id, user_id, account_type, account_no, currency, balance, interest_rate_pa, accrued_interest, updated_at)
        VALUES (?, ?, 'SAVE', ?, 'THB', 0.0, 1.5, 0.0, ?)
        """,
        (wallet_id, user_id, account_no, now),
    )
    return conn.execute(
        """
        SELECT id, account_no, currency, balance, interest_rate_pa, accrued_interest, updated_at
        FROM wallets
        WHERE id = ?
        """,
        (wallet_id,),
    ).fetchone()


# -------------------- Pydantic Models --------------------


class SaveAccount(BaseModel):
    account_no: str
    currency: str = "THB"
    balance_thb: float
    interest_rate_pa: float
    accrued_interest_thb: float


class Transaction(BaseModel):
    id: str
    title: str
    account: AccountType
    category: str
    amount: float
    currency: str
    ref_code: Optional[str] = None
    created_at: str


class TransactionListResponse(BaseModel):
    items: list[Transaction]
    total: int
    limit: int
    offset: int


class DepositWithdrawRequest(BaseModel):
    amount: float = Field(..., gt=0, description="Amount in THB (must be > 0)")
    note: Optional[str] = Field(default=None, max_length=140)

    @field_validator("amount")
    @classmethod
    def _finite_amount(cls, v: float) -> float:
        if not math.isfinite(v):
            raise ValueError("Amount must be a finite number")
        if round(v, 2) <= 0:
            raise ValueError("Amount must be at least 0.01 THB")
        return round(v, 2)

    @field_validator("note")
    @classmethod
    def _clean_note(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = v.strip()
        return cleaned or None


class CashMutationResponse(BaseModel):
    balance_thb: float
    account: SaveAccount
    transaction: Transaction


class BankInfo(BaseModel):
    code: BankCode
    name: str
    name_th: str
    bank_code: str
    fee_thb: float
    supports_instant: bool
    id_format: str


class BankListResponse(BaseModel):
    banks: list[BankInfo]


class TransferConfirmRequest(BaseModel):
    bank: BankCode
    account: str = Field(..., min_length=10, max_length=32)
    amount: float = Field(..., gt=0, description="Transfer amount in THB (must be > 0)")
    note: Optional[str] = Field(default=None, max_length=140)

    @field_validator("amount")
    @classmethod
    def _finite_amount(cls, v: float) -> float:
        if not math.isfinite(v):
            raise ValueError("Amount must be a finite number")
        if round(v, 2) <= 0:
            raise ValueError("Amount must be at least 0.01 THB")
        return round(v, 2)

    @field_validator("note")
    @classmethod
    def _clean_note(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = v.strip()
        return cleaned or None


class TransferConfirmResponse(BaseModel):
    status: str = "CONFIRMED"
    ref_code: str
    bank: BankCode
    recipient_account: str
    amount_thb: float
    fee_thb: float = 0.0
    balance_thb: float
    account: SaveAccount
    transaction: Transaction
    created_at: str


def _row_to_save_account(row) -> SaveAccount:
    return SaveAccount(
        account_no=row["account_no"],
        currency=row["currency"],
        balance_thb=round(float(row["balance"]), 2),
        interest_rate_pa=float(row["interest_rate_pa"]),
        accrued_interest_thb=round(float(row["accrued_interest"]), 2),
    )


def _row_to_transaction(row) -> Transaction:
    return Transaction(
        id=row["id"],
        title=row["title"],
        account=row["account"],
        category=row["category"],
        amount=round(float(row["amount"]), 2),
        currency=row["currency"],
        ref_code=row["ref_code"],
        created_at=row["created_at"],
    )


def _validate_recipient_account(bank: BankCode, raw_account: str) -> str:
    cleaned = raw_account.strip()
    digits = cleaned.replace("-", "").replace(" ", "")
    if not digits.isdigit():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid account number: must contain only digits (hyphens/spaces allowed)",
        )
    if bank == "PromptPay":
        if len(digits) not in (10, 13):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid PromptPay ID: enter a 10-digit Thai mobile number or 13-digit National ID",
            )
    else:
        if not (10 <= len(digits) <= 12):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid {bank} account number: must be 10 to 12 digits",
            )
    return cleaned


# -------------------- FastAPI Application --------------------

app = create_app(
    service_name=SERVICE_NAME,
    title="K+ Invest Cash Savings & Transfers Service",
    port=SERVICE_PORT,
    init_database=True,
)

_base_lifespan = app.router.lifespan_context


@asynccontextmanager
async def _service_lifespan(fastapi_app) -> AsyncIterator[None]:
    async with _base_lifespan(fastapi_app):
        seed_cash_transfer_data()
        yield


app.router.lifespan_context = _service_lifespan


@app.get("/secure/save/account", response_model=SaveAccount, tags=["cash-transfer"])
def get_save_account(user: AuthContext = Depends(get_current_user)) -> SaveAccount:
    """Get K Save THB account balance and 1.5% p.a. accrued interest."""
    seed_cash_transfer_data()
    with db_session() as conn:
        row = _ensure_save_wallet(conn, user.user_id)
        return _row_to_save_account(row)


@app.post("/secure/save/deposit", response_model=CashMutationResponse, tags=["cash-transfer"])
def deposit_save(
    payload: DepositWithdrawRequest,
    user: AuthContext = Depends(get_current_user),
) -> CashMutationResponse:
    """Deposit THB into K Save."""
    seed_cash_transfer_data()
    now = utc_now_iso()
    txn_id = f"txn-{uuid.uuid4().hex[:12]}"
    ref_code = f"DEP-{uuid.uuid4().hex[:8].upper()}"
    title = f"Deposit - {payload.note}" if payload.note else "K Save Deposit"

    with db_session() as conn:
        wallet = _ensure_save_wallet(conn, user.user_id)
        new_balance = round(float(wallet["balance"]) + payload.amount, 2)
        conn.execute(
            "UPDATE wallets SET balance = ?, updated_at = ? WHERE id = ?",
            (new_balance, now, wallet["id"]),
        )
        conn.execute(
            """
            INSERT INTO transactions
            (id, user_id, title, account, category, amount, currency, ref_code, created_at)
            VALUES (?, ?, ?, 'SAVE', 'DEPOSIT', ?, 'THB', ?, ?)
            """,
            (txn_id, user.user_id, title, payload.amount, ref_code, now),
        )
        updated_wallet = conn.execute(
            "SELECT * FROM wallets WHERE id = ?", (wallet["id"],)
        ).fetchone()
        txn_row = conn.execute(
            "SELECT * FROM transactions WHERE id = ?", (txn_id,)
        ).fetchone()

    account_model = _row_to_save_account(updated_wallet)
    return CashMutationResponse(
        balance_thb=account_model.balance_thb,
        account=account_model,
        transaction=_row_to_transaction(txn_row),
    )


@app.post("/secure/save/withdraw", response_model=CashMutationResponse, tags=["cash-transfer"])
def withdraw_save(
    payload: DepositWithdrawRequest,
    user: AuthContext = Depends(get_current_user),
) -> CashMutationResponse:
    """Withdraw THB from K Save with balance validation."""
    seed_cash_transfer_data()
    now = utc_now_iso()
    txn_id = f"txn-{uuid.uuid4().hex[:12]}"
    ref_code = f"WDR-{uuid.uuid4().hex[:8].upper()}"
    title = f"Withdraw - {payload.note}" if payload.note else "K Save Withdrawal"

    with db_session() as conn:
        wallet = _ensure_save_wallet(conn, user.user_id)
        current_balance = round(float(wallet["balance"]), 2)
        if payload.amount > current_balance + 1e-9:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Insufficient balance (available: {current_balance:,.2f} THB, requested: {payload.amount:,.2f} THB)",
            )
        new_balance = round(current_balance - payload.amount, 2)
        conn.execute(
            "UPDATE wallets SET balance = ?, updated_at = ? WHERE id = ?",
            (new_balance, now, wallet["id"]),
        )
        conn.execute(
            """
            INSERT INTO transactions
            (id, user_id, title, account, category, amount, currency, ref_code, created_at)
            VALUES (?, ?, ?, 'SAVE', 'WITHDRAWAL', ?, 'THB', ?, ?)
            """,
            (txn_id, user.user_id, title, -payload.amount, ref_code, now),
        )
        updated_wallet = conn.execute(
            "SELECT * FROM wallets WHERE id = ?", (wallet["id"],)
        ).fetchone()
        txn_row = conn.execute(
            "SELECT * FROM transactions WHERE id = ?", (txn_id,)
        ).fetchone()

    account_model = _row_to_save_account(updated_wallet)
    return CashMutationResponse(
        balance_thb=account_model.balance_thb,
        account=account_model,
        transaction=_row_to_transaction(txn_row),
    )


@app.get(
    "/secure/save/transactions",
    response_model=TransactionListResponse,
    tags=["cash-transfer"],
)
def list_transactions(
    account: Optional[AccountType] = Query(default=None),
    category: Optional[str] = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user: AuthContext = Depends(get_current_user),
) -> TransactionListResponse:
    """List paginated transactions with optional account & category filters."""
    seed_cash_transfer_data()
    clauses = ["user_id = ?"]
    params: list = [user.user_id]

    if account is not None:
        clauses.append("account = ?")
        params.append(account)
    if category is not None and category.strip():
        clauses.append("UPPER(category) = UPPER(?)")
        params.append(category.strip())

    where_sql = " AND ".join(clauses)

    with db_session() as conn:
        total = int(
            conn.execute(
                f"SELECT COUNT(*) AS cnt FROM transactions WHERE {where_sql}",
                params,
            ).fetchone()["cnt"]
        )
        rows = conn.execute(
            f"""
            SELECT id, title, account, category, amount, currency, ref_code, created_at
            FROM transactions
            WHERE {where_sql}
            ORDER BY created_at DESC, rowid DESC
            LIMIT ? OFFSET ?
            """,
            [*params, limit, offset],
        ).fetchall()

    return TransactionListResponse(
        items=[_row_to_transaction(r) for r in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@app.get("/secure/transfer/banks", response_model=BankListResponse, tags=["cash-transfer"])
def list_banks(user: AuthContext = Depends(get_current_user)) -> BankListResponse:
    """List supported Thai banks and PromptPay."""
    _ = user
    return BankListResponse(banks=[BankInfo(**b) for b in SUPPORTED_BANKS])


@app.post(
    "/secure/transfer/confirm",
    response_model=TransferConfirmResponse,
    tags=["cash-transfer"],
)
def confirm_transfer(
    payload: TransferConfirmRequest,
    user: AuthContext = Depends(get_current_user),
) -> TransferConfirmResponse:
    """Confirm PromptPay or Thai interbank transfer from K Save."""
    seed_cash_transfer_data()
    recipient = _validate_recipient_account(payload.bank, payload.account)
    now = utc_now_iso()
    txn_id = f"txn-{uuid.uuid4().hex[:12]}"
    ref_code = f"TRF-{uuid.uuid4().hex[:8].upper()}"
    title = f"Transfer to {payload.bank} {recipient}"
    if payload.note:
        title = f"{title} ({payload.note})"

    with db_session() as conn:
        wallet = _ensure_save_wallet(conn, user.user_id)
        current_balance = round(float(wallet["balance"]), 2)
        if payload.amount > current_balance + 1e-9:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Insufficient balance (available: {current_balance:,.2f} THB, requested: {payload.amount:,.2f} THB)",
            )
        new_balance = round(current_balance - payload.amount, 2)
        conn.execute(
            "UPDATE wallets SET balance = ?, updated_at = ? WHERE id = ?",
            (new_balance, now, wallet["id"]),
        )
        conn.execute(
            """
            INSERT INTO transactions
            (id, user_id, title, account, category, amount, currency, ref_code, created_at)
            VALUES (?, ?, ?, 'SAVE', 'TRANSFER', ?, 'THB', ?, ?)
            """,
            (txn_id, user.user_id, title, -payload.amount, ref_code, now),
        )
        updated_wallet = conn.execute(
            "SELECT * FROM wallets WHERE id = ?", (wallet["id"],)
        ).fetchone()
        txn_row = conn.execute(
            "SELECT * FROM transactions WHERE id = ?", (txn_id,)
        ).fetchone()

    account_model = _row_to_save_account(updated_wallet)
    return TransferConfirmResponse(
        status="CONFIRMED",
        ref_code=ref_code,
        bank=payload.bank,
        recipient_account=recipient,
        amount_thb=payload.amount,
        fee_thb=0.0,
        balance_thb=account_model.balance_thb,
        account=account_model,
        transaction=_row_to_transaction(txn_row),
        created_at=now,
    )
