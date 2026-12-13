"""KAsset Mutual Funds & Monthly DCA Microservice (FastAPI, port 8005)."""

from __future__ import annotations

import hashlib
import json
import math
import random
import sys
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, AsyncIterator, Dict, List, Literal, Optional, Tuple
from uuid import uuid4

# Ensure repository root is importable when invoked as `uvicorn main:app` directly.
_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from fastapi import Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

from backend.shared import (
    AuthContext,
    create_app,
    db_session,
    get_current_user,
    init_db,
    resolve_db_path,
    utc_now_iso,
)

SERVICE_NAME = "funds-dca"
SERVICE_PORT = 8005
CANDLE_CACHE_TTL_SECONDS = 60.0

CandleRange = Literal["1D", "1W", "1M", "3M", "1Y", "ALL"]
DcaStatus = Literal["ACTIVE", "PAUSED"]

FUNDS_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS mutual_funds (
    symbol TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    nav REAL NOT NULL,
    prev_nav REAL NOT NULL,
    risk_level INTEGER NOT NULL,
    expense_ratio REAL NOT NULL,
    category TEXT NOT NULL,
    min_investment_thb REAL NOT NULL DEFAULT 100.0,
    fact_sheet_json TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
"""

KASSET_FUNDS_SEED: List[Dict[str, Any]] = [
    {
        "symbol": "K-USA-A",
        "name": "K US Equity Fund",
        "nav": 18.4521,
        "prev_nav": 18.2940,
        "risk_level": 6,
        "expense_ratio": 1.42,
        "category": "US Equity",
        "min_investment_thb": 100.0,
        "fact_sheet": {
            "amc": "Kasikorn Asset Management (KAsset)",
            "fund_code": "K-USA-A(A)",
            "currency": "THB",
            "dividend_policy": "None (Accumulation)",
            "master_fund": "Morgan Stanley Investment Funds - US Advantage Fund",
            "benchmark": "S&P 500 Total Return Index (THB Hedged)",
            "aum_thb_million": 24680.5,
            "inception_date": "2013-02-22",
            "settlement_days": "T+4",
            "fx_hedging_policy": "Not less than 75% of foreign currency exposure",
            "front_end_fee_pct": 1.50,
            "back_end_fee_pct": 0.0,
            "morningstar_rating": 4,
            "top_holdings": [
                {"name": "Cloudflare Inc.", "weight_pct": 8.4},
                {"name": "Shopify Inc.", "weight_pct": 7.9},
                {"name": "Amazon.com Inc.", "weight_pct": 6.8},
                {"name": "NVIDIA Corp.", "weight_pct": 6.2},
                {"name": "Microsoft Corp.", "weight_pct": 5.5},
            ],
            "returns_pct": {"1M": 2.4, "3M": 6.8, "YTD": 18.5, "1Y": 24.2, "3Y_pa": 11.4},
        },
    },
    {
        "symbol": "K-GTECH",
        "name": "K Global Tech Fund",
        "nav": 12.1033,
        "prev_nav": 11.9612,
        "risk_level": 7,
        "expense_ratio": 1.58,
        "category": "Global Technology",
        "min_investment_thb": 100.0,
        "fact_sheet": {
            "amc": "Kasikorn Asset Management (KAsset)",
            "fund_code": "K-GTECH",
            "currency": "THB",
            "dividend_policy": "None (Accumulation)",
            "master_fund": "T. Rowe Price Funds SICAV - Global Technology Equity Fund",
            "benchmark": "MSCI AC World Information Technology Index (THB Hedged)",
            "aum_thb_million": 11420.0,
            "inception_date": "2020-07-15",
            "settlement_days": "T+4",
            "fx_hedging_policy": "Not less than 75% of foreign currency exposure",
            "front_end_fee_pct": 1.50,
            "back_end_fee_pct": 0.0,
            "morningstar_rating": 4,
            "top_holdings": [
                {"name": "NVIDIA Corp.", "weight_pct": 11.2},
                {"name": "Microsoft Corp.", "weight_pct": 9.8},
                {"name": "Apple Inc.", "weight_pct": 8.5},
                {"name": "TSMC", "weight_pct": 6.9},
                {"name": "Broadcom Inc.", "weight_pct": 5.4},
            ],
            "returns_pct": {"1M": 3.1, "3M": 8.9, "YTD": 26.4, "1Y": 31.8, "3Y_pa": 14.2},
        },
    },
    {
        "symbol": "K-FIXED",
        "name": "K Fixed Income Fund",
        "nav": 11.0207,
        "prev_nav": 11.0185,
        "risk_level": 4,
        "expense_ratio": 0.45,
        "category": "Thai Fixed Income",
        "min_investment_thb": 100.0,
        "fact_sheet": {
            "amc": "Kasikorn Asset Management (KAsset)",
            "fund_code": "K-FIXED-A",
            "currency": "THB",
            "dividend_policy": "None (Accumulation)",
            "master_fund": "Direct investment in Thai government and investment-grade corporate bonds",
            "benchmark": "ThaiBMA Government Bond Index (1-3 Years)",
            "aum_thb_million": 68950.2,
            "inception_date": "2006-08-29",
            "settlement_days": "T+1",
            "fx_hedging_policy": "Full hedging on any foreign bond allocation",
            "front_end_fee_pct": 0.0,
            "back_end_fee_pct": 0.0,
            "morningstar_rating": 5,
            "top_holdings": [
                {"name": "Bank of Thailand Bond (CB276A)", "weight_pct": 18.5},
                {"name": "Ministry of Finance Bond (LB293A)", "weight_pct": 14.2},
                {"name": "PTT PCL Debenture (AAA)", "weight_pct": 6.1},
                {"name": "CP ALL PCL Debenture (AA-)", "weight_pct": 5.3},
                {"name": "Siam Cement PCL Debenture (A+)", "weight_pct": 4.8},
            ],
            "returns_pct": {"1M": 0.22, "3M": 0.68, "YTD": 2.35, "1Y": 2.62, "3Y_pa": 2.15},
        },
    },
    {
        "symbol": "K-SET50",
        "name": "K SET 50 Index Fund",
        "nav": 14.8250,
        "prev_nav": 14.7620,
        "risk_level": 6,
        "expense_ratio": 0.58,
        "category": "Thai Equity",
        "min_investment_thb": 100.0,
        "fact_sheet": {
            "amc": "Kasikorn Asset Management (KAsset)",
            "fund_code": "K-SET50",
            "currency": "THB",
            "dividend_policy": "None (Accumulation)",
            "master_fund": "Passive replication of SET50 Index",
            "benchmark": "SET50 Total Return Index (SET50 TRI)",
            "aum_thb_million": 15840.8,
            "inception_date": "2016-06-14",
            "settlement_days": "T+2",
            "fx_hedging_policy": "None (THB domestic equities)",
            "front_end_fee_pct": 0.0,
            "back_end_fee_pct": 0.0,
            "morningstar_rating": 4,
            "top_holdings": [
                {"name": "Delta Electronics (Thailand) PCL", "weight_pct": 10.4},
                {"name": "PTT PCL", "weight_pct": 8.9},
                {"name": "Airports of Thailand PCL", "weight_pct": 7.6},
                {"name": "Advanced Info Service PCL", "weight_pct": 6.8},
                {"name": "CP ALL PCL", "weight_pct": 5.9},
            ],
            "returns_pct": {"1M": 1.1, "3M": 3.4, "YTD": 5.8, "1Y": 7.2, "3Y_pa": 2.9},
        },
    },
    {
        "symbol": "K-GOLD-A",
        "name": "K Gold-A(A) Fund",
        "nav": 16.3410,
        "prev_nav": 16.2180,
        "risk_level": 8,
        "expense_ratio": 0.82,
        "category": "Commodities / Gold",
        "min_investment_thb": 100.0,
        "fact_sheet": {
            "amc": "Kasikorn Asset Management (KAsset)",
            "fund_code": "K-GOLD-A(A)",
            "currency": "THB",
            "dividend_policy": "None (Accumulation)",
            "master_fund": "SPDR Gold Trust (GLD)",
            "benchmark": "LBMA Gold Price PM (THB Hedged 90%)",
            "aum_thb_million": 19230.4,
            "inception_date": "2018-09-12",
            "settlement_days": "T+3",
            "fx_hedging_policy": "Not less than 90% of USD exposure",
            "front_end_fee_pct": 0.50,
            "back_end_fee_pct": 0.0,
            "morningstar_rating": 5,
            "top_holdings": [
                {"name": "SPDR Gold Trust (Physical Gold Bullion)", "weight_pct": 98.6},
                {"name": "THB Cash & FX Hedging Instruments", "weight_pct": 1.4},
            ],
            "returns_pct": {"1M": 1.9, "3M": 6.2, "YTD": 21.4, "1Y": 27.8, "3Y_pa": 13.6},
        },
    },
    {
        "symbol": "K-VIETNAM",
        "name": "K Vietnam Equity Fund",
        "nav": 13.5620,
        "prev_nav": 13.4890,
        "risk_level": 6,
        "expense_ratio": 1.65,
        "category": "ASEAN Equity",
        "min_investment_thb": 100.0,
        "fact_sheet": {
            "amc": "Kasikorn Asset Management (KAsset)",
            "fund_code": "K-VIETNAM",
            "currency": "THB",
            "dividend_policy": "None (Accumulation)",
            "master_fund": "Direct active portfolio of HOSE / HNX Vietnamese equities",
            "benchmark": "VN30 Total Return Index (THB)",
            "aum_thb_million": 8740.6,
            "inception_date": "2018-10-25",
            "settlement_days": "T+5",
            "fx_hedging_policy": "Discretionary FX hedging per market conditions",
            "front_end_fee_pct": 1.50,
            "back_end_fee_pct": 0.0,
            "morningstar_rating": 4,
            "top_holdings": [
                {"name": "FPT Corporation", "weight_pct": 9.6},
                {"name": "Asia Commercial Bank (ACB)", "weight_pct": 8.2},
                {"name": "Mobile World Investment Corp (MWG)", "weight_pct": 7.4},
                {"name": "Hoa Phat Group (HPG)", "weight_pct": 6.5},
                {"name": "Vietcombank (VCB)", "weight_pct": 6.1},
            ],
            "returns_pct": {"1M": 1.6, "3M": 4.9, "YTD": 14.3, "1Y": 16.9, "3Y_pa": 6.8},
        },
    },
    {
        "symbol": "K-CHINA",
        "name": "K China Equity Fund",
        "nav": 9.8745,
        "prev_nav": 9.9410,
        "risk_level": 6,
        "expense_ratio": 1.55,
        "category": "Greater China Equity",
        "min_investment_thb": 100.0,
        "fact_sheet": {
            "amc": "Kasikorn Asset Management (KAsset)",
            "fund_code": "K-CHINA-A(A)",
            "currency": "THB",
            "dividend_policy": "None (Accumulation)",
            "master_fund": "JPMorgan Funds - China Fund (Class JPM China I)",
            "benchmark": "MSCI China 10/40 Index (THB Hedged)",
            "aum_thb_million": 13510.0,
            "inception_date": "2010-04-28",
            "settlement_days": "T+4",
            "fx_hedging_policy": "Not less than 75% of foreign currency exposure",
            "front_end_fee_pct": 1.50,
            "back_end_fee_pct": 0.0,
            "morningstar_rating": 3,
            "top_holdings": [
                {"name": "Tencent Holdings Ltd.", "weight_pct": 9.9},
                {"name": "Alibaba Group Holding Ltd.", "weight_pct": 8.7},
                {"name": "Meituan", "weight_pct": 6.4},
                {"name": "PDD Holdings Inc.", "weight_pct": 5.8},
                {"name": "BYD Company Ltd.", "weight_pct": 4.9},
            ],
            "returns_pct": {"1M": -0.8, "3M": 5.2, "YTD": 11.6, "1Y": 13.4, "3Y_pa": -4.2},
        },
    },
]

# In-memory TTL cache for generated NAV candle series: (symbol, range, nav) -> (expires_at, candles)
_CANDLE_CACHE: Dict[Tuple[str, str, float], Tuple[float, List[Dict[str, Any]]]] = {}


# -------------------- Pydantic Models --------------------


class MutualFundModel(BaseModel):
    symbol: str
    name: str
    nav: float
    prev_nav: float
    change_pct: float
    risk_level: int = Field(..., ge=1, le=8)
    expense_ratio: float
    category: str
    min_investment_thb: float
    fact_sheet: Dict[str, Any] = Field(default_factory=dict)


class CandleModel(BaseModel):
    ts: int
    open: float
    high: float
    low: float
    close: float
    volume: Optional[float] = None


class FundBuyRequest(BaseModel):
    symbol: str = Field(..., min_length=1, description="KAsset mutual fund symbol, e.g. K-USA-A")
    amount_thb: float = Field(..., ge=100.0, description="Purchase amount in THB (minimum 100 THB)")


class FundRedeemRequest(BaseModel):
    symbol: str = Field(..., min_length=1, description="KAsset mutual fund symbol to redeem")
    units: Optional[float] = Field(default=None, gt=0.0, description="Number of fund units to redeem")
    amount_thb: Optional[float] = Field(default=None, gt=0.0, description="Target redemption value in THB")


class OrderModel(BaseModel):
    id: str
    symbol: str
    market: Literal["US", "TH", "FUND", "GOLD"]
    side: Literal["BUY", "SELL"]
    order_type: Literal["MARKET", "LIMIT"]
    qty: float
    price: float
    amount: float
    currency: Literal["USD", "THB"]
    status: str
    created_at: str


class FundTradeResponse(OrderModel):
    remaining_balance_thb: float
    holding_units: float


class DcaPlanModel(BaseModel):
    id: str
    symbol: str
    amount_thb: float
    day_of_month: int = Field(..., ge=1, le=28)
    status: DcaStatus
    created_at: str


class DcaPlanCreateRequest(BaseModel):
    symbol: str = Field(..., min_length=1)
    amount_thb: float = Field(..., ge=100.0, description="Monthly DCA amount in THB (minimum 100 THB)")
    day_of_month: int = Field(..., ge=1, le=28, description="Execution day of month (1-28)")


class DcaPlanUpdateRequest(BaseModel):
    status: Optional[DcaStatus] = None
    amount_thb: Optional[float] = Field(default=None, ge=100.0)
    day_of_month: Optional[int] = Field(default=None, ge=1, le=28)


class DeletePlanResponse(BaseModel):
    deleted: bool
    id: str


# -------------------- Database Initialization --------------------


def init_funds_db() -> Path:
    """Ensure core tables and mutual_funds catalog are created and seeded idempotently."""
    db_path = init_db()
    now = utc_now_iso()
    with db_session(db_path) as conn:
        conn.executescript(FUNDS_SCHEMA_SQL)
        for fund in KASSET_FUNDS_SEED:
            conn.execute(
                """
                INSERT OR IGNORE INTO mutual_funds
                (symbol, name, nav, prev_nav, risk_level, expense_ratio, category, min_investment_thb, fact_sheet_json, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    fund["symbol"],
                    fund["name"],
                    fund["nav"],
                    fund["prev_nav"],
                    fund["risk_level"],
                    fund["expense_ratio"],
                    fund["category"],
                    fund["min_investment_thb"],
                    json.dumps(fund["fact_sheet"]),
                    now,
                ),
            )
    return db_path


def _ensure_ready() -> None:
    """Guarantee SQLite schema and seeds exist for the active KINVEST_DB_PATH."""
    resolved = resolve_db_path()
    if not resolved.exists():
        init_funds_db()
        return
    with db_session(resolved) as conn:
        row = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='mutual_funds'"
        ).fetchone()
    if row is None:
        init_funds_db()


def _normalize_symbol(symbol: str) -> str:
    return symbol.strip().upper()


def _row_to_fund(row: Any) -> MutualFundModel:
    nav = float(row["nav"])
    prev_nav = float(row["prev_nav"])
    change_pct = round(((nav - prev_nav) / prev_nav) * 100.0, 2) if prev_nav > 0 else 0.0
    fact_sheet = json.loads(row["fact_sheet_json"]) if row["fact_sheet_json"] else {}
    return MutualFundModel(
        symbol=row["symbol"],
        name=row["name"],
        nav=round(nav, 4),
        prev_nav=round(prev_nav, 4),
        change_pct=change_pct,
        risk_level=int(row["risk_level"]),
        expense_ratio=float(row["expense_ratio"]),
        category=row["category"],
        min_investment_thb=float(row["min_investment_thb"]),
        fact_sheet=fact_sheet,
    )


def _get_fund_or_404(conn: Any, symbol: str) -> MutualFundModel:
    sym = _normalize_symbol(symbol)
    row = conn.execute("SELECT * FROM mutual_funds WHERE symbol = ?", (sym,)).fetchone()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Mutual fund '{sym}' not found. Available funds can be listed via GET /public/funds.",
        )
    return _row_to_fund(row)


def _row_to_order(row: Any) -> OrderModel:
    return OrderModel(
        id=row["id"],
        symbol=row["symbol"],
        market=row["market"],
        side=row["side"],
        order_type=row["order_type"],
        qty=float(row["qty"]),
        price=float(row["price"]),
        amount=float(row["amount"]),
        currency=row["currency"],
        status=row["status"],
        created_at=row["created_at"],
    )


def _row_to_dca_plan(row: Any) -> DcaPlanModel:
    return DcaPlanModel(
        id=row["id"],
        symbol=row["symbol"],
        amount_thb=float(row["amount_thb"]),
        day_of_month=int(row["day_of_month"]),
        status=row["status"],
        created_at=row["created_at"],
    )


# -------------------- Historical NAV Candle Generator --------------------


_RANGE_SPECS: Dict[str, Tuple[int, int, float]] = {
    # range: (num_points, step_seconds, base_volatility_per_step)
    "1D": (24, 3600, 0.0012),
    "1W": (7, 86400, 0.0045),
    "1M": (30, 86400, 0.0065),
    "3M": (90, 86400, 0.0075),
    "1Y": (52, 7 * 86400, 0.0150),
    "ALL": (60, 30 * 86400, 0.0260),
}


def generate_nav_candles(fund: MutualFundModel, range_key: CandleRange) -> List[CandleModel]:
    """Return cached deterministic historical NAV OHLC candles anchored to the current NAV."""
    cache_key = (fund.symbol, range_key, fund.nav)
    now_mono = time.monotonic()
    cached = _CANDLE_CACHE.get(cache_key)
    if cached and cached[0] > now_mono:
        return [CandleModel(**item) for item in cached[1]]

    num_points, step_secs, base_vol = _RANGE_SPECS[range_key]
    # Scale volatility modestly with fund risk level (1..8)
    vol = base_vol * (0.4 + 0.15 * fund.risk_level)

    seed_bytes = hashlib.sha256(f"{fund.symbol}:{range_key}".encode("utf-8")).digest()
    rng = random.Random(int.from_bytes(seed_bytes[:8], "big"))

    # Anchor timestamps to a clean boundary in UTC
    now_ts = int(time.time())
    end_ts = (now_ts // step_secs) * step_secs

    # Build a normalized random walk backwards from current NAV so final close == fund.nav
    closes = [fund.nav]
    for i in range(num_points - 1):
        drift = 0.0004 * (fund.risk_level / 6.0)
        shock = rng.gauss(0.0, vol)
        wave = math.sin(i * 0.35) * vol * 0.25
        prev_close = closes[-1] / max(0.5, 1.0 + drift + shock + wave)
        closes.append(max(0.5, prev_close))
    closes.reverse()

    candles_raw: List[Dict[str, Any]] = []
    for idx in range(num_points):
        ts = end_ts - (num_points - 1 - idx) * step_secs
        close_px = round(closes[idx], 4)
        open_px = round(closes[idx - 1], 4) if idx > 0 else round(close_px * (1.0 - rng.uniform(-vol * 0.4, vol * 0.4)), 4)
        wick_up = abs(rng.gauss(0.0, vol * 0.35))
        wick_dn = abs(rng.gauss(0.0, vol * 0.35))
        high_px = round(max(open_px, close_px) * (1.0 + wick_up), 4)
        low_px = round(max(0.01, min(open_px, close_px) * (1.0 - wick_dn)), 4)
        candles_raw.append(
            {
                "ts": ts,
                "open": open_px,
                "high": high_px,
                "low": low_px,
                "close": close_px,
                "volume": None,
            }
        )

    _CANDLE_CACHE[cache_key] = (now_mono + CANDLE_CACHE_TTL_SECONDS, candles_raw)
    return [CandleModel(**item) for item in candles_raw]


# -------------------- FastAPI Application --------------------


app = create_app(
    service_name=SERVICE_NAME,
    title="KAsset Mutual Funds & Monthly DCA Service",
    version="1.0.0",
    port=SERVICE_PORT,
)

_base_lifespan = app.router.lifespan_context


@asynccontextmanager
async def _funds_lifespan(application: Any) -> AsyncIterator[None]:
    async with _base_lifespan(application):
        init_funds_db()
        yield


app.router.lifespan_context = _funds_lifespan


# -------------------- Public Fund Endpoints --------------------


@app.get("/public/funds", response_model=List[MutualFundModel], tags=["funds-dca"])
def list_funds(
    category: Optional[str] = Query(default=None, description="Filter by fund category (case-insensitive substring)"),
    max_risk: Optional[int] = Query(default=None, ge=1, le=8, description="Filter funds with risk_level <= max_risk"),
    search: Optional[str] = Query(default=None, description="Filter by symbol or name substring"),
) -> List[MutualFundModel]:
    """List KAsset mutual funds with NAV, risk level (1-8), expense ratio, and fact sheet."""
    _ensure_ready()
    with db_session() as conn:
        rows = conn.execute("SELECT * FROM mutual_funds ORDER BY rowid ASC").fetchall()

    funds = [_row_to_fund(r) for r in rows]
    if category:
        cat_l = category.strip().lower()
        funds = [f for f in funds if cat_l in f.category.lower()]
    if max_risk is not None:
        funds = [f for f in funds if f.risk_level <= max_risk]
    if search:
        q = search.strip().lower()
        funds = [f for f in funds if q in f.symbol.lower() or q in f.name.lower()]
    return funds


@app.get("/public/funds/{symbol}", response_model=MutualFundModel, tags=["funds-dca"])
def get_fund_detail(symbol: str) -> MutualFundModel:
    """Get KAsset mutual fund detail and fact sheet metadata."""
    _ensure_ready()
    with db_session() as conn:
        return _get_fund_or_404(conn, symbol)


@app.get("/public/funds/{symbol}/candles", response_model=List[CandleModel], tags=["funds-dca"])
def get_fund_candles(
    symbol: str,
    range: CandleRange = Query(default="1M", description="Timeframe: 1D, 1W, 1M, 3M, 1Y, or ALL"),
) -> List[CandleModel]:
    """Get historical NAV OHLC candles for a mutual fund."""
    _ensure_ready()
    with db_session() as conn:
        fund = _get_fund_or_404(conn, symbol)
    return generate_nav_candles(fund, range)


# -------------------- Secure Fund Trading Endpoints --------------------


@app.post("/secure/funds/buy", response_model=FundTradeResponse, tags=["funds-dca"])
def buy_fund(
    payload: FundBuyRequest,
    user: AuthContext = Depends(get_current_user),
) -> FundTradeResponse:
    """Place a lump-sum mutual fund purchase debited from K Save THB (minimum 100 THB)."""
    _ensure_ready()
    now = utc_now_iso()
    amount_thb = round(float(payload.amount_thb), 2)

    with db_session() as conn:
        fund = _get_fund_or_404(conn, payload.symbol)
        if amount_thb < fund.min_investment_thb:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Minimum investment for {fund.symbol} is {fund.min_investment_thb:.2f} THB.",
            )

        wallet = conn.execute(
            """
            SELECT id, balance FROM wallets
            WHERE user_id = ? AND account_type = 'SAVE' AND currency = 'THB'
            """,
            (user.user_id,),
        ).fetchone()
        if wallet is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="K Save THB wallet not found for this customer.",
            )

        balance = float(wallet["balance"])
        if amount_thb > balance + 1e-9:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Insufficient THB balance in K Save account (available: {balance:,.2f} THB, required: {amount_thb:,.2f} THB).",
            )

        new_balance = round(balance - amount_thb, 2)
        units = round(amount_thb / fund.nav, 6)

        conn.execute(
            "UPDATE wallets SET balance = ?, updated_at = ? WHERE id = ?",
            (new_balance, now, wallet["id"]),
        )

        existing_holding = conn.execute(
            "SELECT id, qty, cost FROM holdings WHERE user_id = ? AND symbol = ?",
            (user.user_id, fund.symbol),
        ).fetchone()
        if existing_holding is None:
            new_units = units
            conn.execute(
                """
                INSERT INTO holdings (user_id, symbol, market, currency, qty, cost, updated_at)
                VALUES (?, ?, 'FUND', 'THB', ?, ?, ?)
                """,
                (user.user_id, fund.symbol, new_units, amount_thb, now),
            )
        else:
            new_units = round(float(existing_holding["qty"]) + units, 6)
            new_cost = round(float(existing_holding["cost"]) + amount_thb, 2)
            conn.execute(
                "UPDATE holdings SET qty = ?, cost = ?, updated_at = ? WHERE id = ?",
                (new_units, new_cost, now, existing_holding["id"]),
            )

        order_id = f"ord-fund-{uuid4().hex[:8]}"
        conn.execute(
            """
            INSERT INTO orders
            (id, user_id, symbol, market, side, order_type, qty, price, amount, currency, status, created_at)
            VALUES (?, ?, ?, 'FUND', 'BUY', 'MARKET', ?, ?, ?, 'THB', 'FILLED', ?)
            """,
            (order_id, user.user_id, fund.symbol, units, fund.nav, amount_thb, now),
        )

        txn_id = f"txn-{uuid4().hex[:8]}"
        conn.execute(
            """
            INSERT INTO transactions
            (id, user_id, title, account, category, amount, currency, ref_code, created_at)
            VALUES (?, ?, ?, 'INVEST', 'FUND_BUY', ?, 'THB', ?, ?)
            """,
            (
                txn_id,
                user.user_id,
                f"Buy {fund.symbol} ({units:.4f} units @ {fund.nav:.4f})",
                -amount_thb,
                order_id,
                now,
            ),
        )

    return FundTradeResponse(
        id=order_id,
        symbol=fund.symbol,
        market="FUND",
        side="BUY",
        order_type="MARKET",
        qty=units,
        price=fund.nav,
        amount=amount_thb,
        currency="THB",
        status="FILLED",
        created_at=now,
        remaining_balance_thb=new_balance,
        holding_units=new_units,
    )


@app.post("/secure/funds/redeem", response_model=FundTradeResponse, tags=["funds-dca"])
def redeem_fund(
    payload: FundRedeemRequest,
    user: AuthContext = Depends(get_current_user),
) -> FundTradeResponse:
    """Redeem mutual fund units back into K Save THB by units or target THB amount."""
    _ensure_ready()
    if payload.units is None and payload.amount_thb is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Provide either 'units' or 'amount_thb' to redeem.",
        )
    if payload.units is not None and payload.amount_thb is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Provide only one of 'units' or 'amount_thb', not both.",
        )

    now = utc_now_iso()
    with db_session() as conn:
        fund = _get_fund_or_404(conn, payload.symbol)

        holding = conn.execute(
            "SELECT id, qty, cost FROM holdings WHERE user_id = ? AND symbol = ? AND market = 'FUND'",
            (user.user_id, fund.symbol),
        ).fetchone()
        if holding is None or float(holding["qty"]) <= 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"You do not hold any units of {fund.symbol} to redeem.",
            )

        held_units = float(holding["qty"])
        held_cost = float(holding["cost"])

        if payload.units is not None:
            redeem_units = float(payload.units)
            proceeds_thb = round(redeem_units * fund.nav, 2)
        else:
            proceeds_thb = round(float(payload.amount_thb), 2)
            redeem_units = proceeds_thb / fund.nav

        if redeem_units > held_units + 1e-6:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Insufficient units of {fund.symbol} (held: {held_units:.4f}, requested: {redeem_units:.4f}).",
            )

        redeem_units = round(min(redeem_units, held_units), 6)
        remaining_units = round(held_units - redeem_units, 6)

        if remaining_units < 1e-6:
            remaining_units = 0.0
            conn.execute("DELETE FROM holdings WHERE id = ?", (holding["id"],))
        else:
            remaining_cost = round(max(0.0, held_cost * (remaining_units / held_units)), 2)
            conn.execute(
                "UPDATE holdings SET qty = ?, cost = ?, updated_at = ? WHERE id = ?",
                (remaining_units, remaining_cost, now, holding["id"]),
            )

        wallet = conn.execute(
            """
            SELECT id, balance FROM wallets
            WHERE user_id = ? AND account_type = 'SAVE' AND currency = 'THB'
            """,
            (user.user_id,),
        ).fetchone()
        if wallet is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="K Save THB wallet not found for this customer.",
            )

        new_balance = round(float(wallet["balance"]) + proceeds_thb, 2)
        conn.execute(
            "UPDATE wallets SET balance = ?, updated_at = ? WHERE id = ?",
            (new_balance, now, wallet["id"]),
        )

        order_id = f"ord-fund-{uuid4().hex[:8]}"
        conn.execute(
            """
            INSERT INTO orders
            (id, user_id, symbol, market, side, order_type, qty, price, amount, currency, status, created_at)
            VALUES (?, ?, ?, 'FUND', 'SELL', 'MARKET', ?, ?, ?, 'THB', 'FILLED', ?)
            """,
            (order_id, user.user_id, fund.symbol, redeem_units, fund.nav, proceeds_thb, now),
        )

        txn_id = f"txn-{uuid4().hex[:8]}"
        conn.execute(
            """
            INSERT INTO transactions
            (id, user_id, title, account, category, amount, currency, ref_code, created_at)
            VALUES (?, ?, ?, 'INVEST', 'FUND_REDEEM', ?, 'THB', ?, ?)
            """,
            (
                txn_id,
                user.user_id,
                f"Redeem {fund.symbol} ({redeem_units:.4f} units @ {fund.nav:.4f})",
                proceeds_thb,
                order_id,
                now,
            ),
        )

    return FundTradeResponse(
        id=order_id,
        symbol=fund.symbol,
        market="FUND",
        side="SELL",
        order_type="MARKET",
        qty=redeem_units,
        price=fund.nav,
        amount=proceeds_thb,
        currency="THB",
        status="FILLED",
        created_at=now,
        remaining_balance_thb=new_balance,
        holding_units=remaining_units,
    )


@app.get("/secure/funds/orders", response_model=List[OrderModel], tags=["funds-dca"])
def list_fund_orders(
    symbol: Optional[str] = Query(default=None, description="Optional fund symbol filter"),
    limit: int = Query(default=50, ge=1, le=200),
    user: AuthContext = Depends(get_current_user),
) -> List[OrderModel]:
    """List mutual fund buy and redemption orders for the current customer."""
    _ensure_ready()
    with db_session() as conn:
        if symbol:
            sym = _normalize_symbol(symbol)
            rows = conn.execute(
                """
                SELECT * FROM orders
                WHERE user_id = ? AND market = 'FUND' AND symbol = ?
                ORDER BY created_at DESC, rowid DESC
                LIMIT ?
                """,
                (user.user_id, sym, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT * FROM orders
                WHERE user_id = ? AND market = 'FUND'
                ORDER BY created_at DESC, rowid DESC
                LIMIT ?
                """,
                (user.user_id, limit),
            ).fetchall()
    return [_row_to_order(r) for r in rows]


# -------------------- Secure Monthly DCA Endpoints --------------------


@app.get("/secure/dca/plans", response_model=List[DcaPlanModel], tags=["funds-dca"])
def list_dca_plans(
    plan_status: Optional[DcaStatus] = Query(default=None, alias="status"),
    symbol: Optional[str] = Query(default=None),
    user: AuthContext = Depends(get_current_user),
) -> List[DcaPlanModel]:
    """List recurring monthly DCA plans for the current customer."""
    _ensure_ready()
    clauses = ["user_id = ?"]
    params: List[Any] = [user.user_id]
    if plan_status is not None:
        clauses.append("status = ?")
        params.append(plan_status)
    if symbol:
        clauses.append("symbol = ?")
        params.append(_normalize_symbol(symbol))

    where_sql = " AND ".join(clauses)
    with db_session() as conn:
        rows = conn.execute(
            f"SELECT * FROM dca_plans WHERE {where_sql} ORDER BY created_at DESC, rowid DESC",
            params,
        ).fetchall()
    return [_row_to_dca_plan(r) for r in rows]


@app.post("/secure/dca/plans", response_model=DcaPlanModel, tags=["funds-dca"])
def create_dca_plan(
    payload: DcaPlanCreateRequest,
    user: AuthContext = Depends(get_current_user),
) -> DcaPlanModel:
    """Create a recurring monthly DCA plan (minimum 100 THB, day 1-28)."""
    _ensure_ready()
    now = utc_now_iso()
    amount_thb = round(float(payload.amount_thb), 2)

    with db_session() as conn:
        fund = _get_fund_or_404(conn, payload.symbol)
        if amount_thb < fund.min_investment_thb:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Minimum DCA amount for {fund.symbol} is {fund.min_investment_thb:.2f} THB.",
            )

        plan_id = f"dca-{uuid4().hex[:8]}"
        conn.execute(
            """
            INSERT INTO dca_plans (id, user_id, symbol, amount_thb, day_of_month, status, created_at)
            VALUES (?, ?, ?, ?, ?, 'ACTIVE', ?)
            """,
            (plan_id, user.user_id, fund.symbol, amount_thb, payload.day_of_month, now),
        )
        # Mark 'Set up a DCA plan' mission as completed (matches mock_api.dart)
        conn.execute(
            "UPDATE missions SET done = 1 WHERE id = 'm3' AND user_id = ?",
            (user.user_id,),
        )
        row = conn.execute("SELECT * FROM dca_plans WHERE id = ?", (plan_id,)).fetchone()
    return _row_to_dca_plan(row)


@app.patch("/secure/dca/plans/{plan_id}", response_model=DcaPlanModel, tags=["funds-dca"])
def update_dca_plan(
    plan_id: str,
    payload: DcaPlanUpdateRequest,
    user: AuthContext = Depends(get_current_user),
) -> DcaPlanModel:
    """Pause, resume, or update amount/day of a monthly DCA plan."""
    _ensure_ready()
    if payload.status is None and payload.amount_thb is None and payload.day_of_month is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Provide at least one field to update: status, amount_thb, or day_of_month.",
        )

    with db_session() as conn:
        existing = conn.execute(
            "SELECT * FROM dca_plans WHERE id = ? AND user_id = ?",
            (plan_id, user.user_id),
        ).fetchone()
        if existing is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"DCA plan '{plan_id}' not found.",
            )

        new_status = payload.status if payload.status is not None else existing["status"]
        new_amount = round(float(payload.amount_thb), 2) if payload.amount_thb is not None else float(existing["amount_thb"])
        new_day = int(payload.day_of_month) if payload.day_of_month is not None else int(existing["day_of_month"])

        conn.execute(
            """
            UPDATE dca_plans
            SET status = ?, amount_thb = ?, day_of_month = ?
            WHERE id = ? AND user_id = ?
            """,
            (new_status, new_amount, new_day, plan_id, user.user_id),
        )
        updated = conn.execute("SELECT * FROM dca_plans WHERE id = ?", (plan_id,)).fetchone()
    return _row_to_dca_plan(updated)


@app.delete("/secure/dca/plans/{plan_id}", response_model=DeletePlanResponse, tags=["funds-dca"])
def delete_dca_plan(
    plan_id: str,
    user: AuthContext = Depends(get_current_user),
) -> DeletePlanResponse:
    """Delete a monthly DCA plan."""
    _ensure_ready()
    with db_session() as conn:
        cur = conn.execute(
            "DELETE FROM dca_plans WHERE id = ? AND user_id = ?",
            (plan_id, user.user_id),
        )
        if cur.rowcount == 0:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"DCA plan '{plan_id}' not found.",
            )
    return DeletePlanResponse(deleted=True, id=plan_id)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=SERVICE_PORT)
