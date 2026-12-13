"""Multi-Currency FX & FCD Wallet Service (FastAPI, port 8003).

Route prefixes: /public/fx, /secure/fx, /secure/fcd
"""

import hashlib
import logging
import math
import os
import sys
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Literal, Optional, Tuple

import httpx
from fastapi import Depends, HTTPException, Query, status
from pydantic import BaseModel, Field, field_validator

# Ensure repository root is importable regardless of working directory.
_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from backend.shared import (  # noqa: E402
    DEMO_USER_ID,
    AuthContext,
    create_app,
    db_session,
    get_current_user,
    init_db,
    utc_now_iso,
)

logger = logging.getLogger("kinvest.fx_fcd")

SERVICE_NAME = "fx-fcd"
SERVICE_PORT = 8003

SUPPORTED_CURRENCIES: Tuple[str, ...] = ("USD", "JPY", "EUR", "GBP", "SGD")
CurrencyCode = Literal["USD", "JPY", "EUR", "GBP", "SGD"]
OrderSide = Literal["BUY", "SELL"]
CandleRange = Literal["1D", "1W", "1M", "3M", "1Y", "ALL"]

# Currency metadata: Yahoo Finance ticker against THB, fallback mid rate,
# half-spread in THB (so buy = mid + half_spread, sell = mid - half_spread),
# display precision, and default FCD account number suffix.
FX_CONFIG: Dict[str, Dict[str, object]] = {
    "USD": {
        "yahoo_symbol": "THB=X",
        "fallback_mid": 34.15,
        "half_spread_ratio": 0.10 / 34.15,  # 34.15 -> buy 34.25, sell 34.05
        "precision": 2,
        "account_no": "800-1-23456-7",
        "interest_rate_pa": 0.25,
    },
    "JPY": {
        "yahoo_symbol": "JPYTHB=X",
        "fallback_mid": 0.2280,
        "half_spread_ratio": 0.0015 / 0.2280,  # 0.2280 -> buy 0.2295, sell 0.2265
        "precision": 4,
        "account_no": "800-1-23456-8",
        "interest_rate_pa": 0.0,
    },
    "EUR": {
        "yahoo_symbol": "EURTHB=X",
        "fallback_mid": 37.10,
        "half_spread_ratio": 0.15 / 37.10,  # 37.10 -> buy 37.25, sell 36.95
        "precision": 2,
        "account_no": "800-1-23456-9",
        "interest_rate_pa": 0.0,
    },
    "GBP": {
        "yahoo_symbol": "GBPTHB=X",
        "fallback_mid": 43.55,
        "half_spread_ratio": 0.20 / 43.55,  # 43.55 -> buy 43.75, sell 43.35
        "precision": 2,
        "account_no": "800-1-23457-0",
        "interest_rate_pa": 0.0,
    },
    "SGD": {
        "yahoo_symbol": "SGDTHB=X",
        "fallback_mid": 25.55,
        "half_spread_ratio": 0.13 / 25.55,  # 25.55 -> buy 25.68, sell 25.42
        "precision": 2,
        "account_no": "800-1-23457-1",
        "interest_rate_pa": 0.0,
    },
}

RANGE_TO_YAHOO: Dict[str, Tuple[str, str, int, int]] = {
    # range_key: (yahoo_range, yahoo_interval, fallback_points, step_seconds)
    "1D": ("1d", "15m", 32, 15 * 60),
    "1W": ("5d", "1h", 40, 3600),
    "1M": ("1mo", "1d", 30, 86400),
    "3M": ("3mo", "1d", 65, 86400),
    "1Y": ("1y", "1wk", 52, 7 * 86400),
    "ALL": ("5y", "1mo", 60, 30 * 86400),
}

YAHOO_CHART_URL = "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
YAHOO_TIMEOUT_SECONDS = float(os.getenv("KINVEST_FX_TIMEOUT", "2.5"))
RATE_CACHE_TTL_SECONDS = float(os.getenv("KINVEST_FX_CACHE_TTL", "60"))
HISTORY_CACHE_TTL_SECONDS = float(os.getenv("KINVEST_FX_HISTORY_CACHE_TTL", "120"))

FX_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS fx_ledger (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    currency TEXT NOT NULL,
    pair TEXT NOT NULL,
    side TEXT NOT NULL,
    foreign_amount REAL NOT NULL,
    thb_amount REAL NOT NULL,
    rate_thb REAL NOT NULL,
    mid_thb REAL NOT NULL,
    spread_thb REAL NOT NULL,
    spread_cost_thb REAL NOT NULL,
    source TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'FILLED',
    ref_code TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""


# ---------------------------------------------------------------------------
# In-memory TTL caches
# ---------------------------------------------------------------------------


class _TTLCache:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._store: Dict[str, Tuple[float, object]] = {}

    def get(self, key: str) -> Optional[object]:
        with self._lock:
            entry = self._store.get(key)
            if entry is None:
                return None
            expires_at, value = entry
            if time.monotonic() > expires_at:
                self._store.pop(key, None)
                return None
            return value

    def set(self, key: str, value: object, ttl: float) -> None:
        with self._lock:
            self._store[key] = (time.monotonic() + ttl, value)

    def clear(self) -> None:
        with self._lock:
            self._store.clear()


_rate_cache = _TTLCache()
_history_cache = _TTLCache()


def clear_caches() -> None:
    """Clear in-memory FX rate and history caches (useful in tests)."""
    _rate_cache.clear()
    _history_cache.clear()


# ---------------------------------------------------------------------------
# Database initialization & seeding
# ---------------------------------------------------------------------------


def init_fx_db() -> None:
    """Initialize core tables plus fx_ledger and seed realistic demo FX history."""
    init_db()
    with db_session() as conn:
        conn.executescript(FX_SCHEMA_SQL)
        existing = conn.execute(
            "SELECT COUNT(1) AS cnt FROM fx_ledger WHERE user_id = ?",
            (DEMO_USER_ID,),
        ).fetchone()
        if existing and existing["cnt"] > 0:
            return

        now = datetime.now(timezone.utc)
        t1 = (now - timedelta(days=5)).isoformat()
        t2 = (now - timedelta(days=2)).isoformat()
        seed_rows = [
            (
                "fx-seed-1",
                DEMO_USER_ID,
                "USD",
                "USDTHB",
                "BUY",
                1000.0,
                34250.0,
                34.25,
                34.15,
                0.20,
                100.0,
                "seeded_fallback",
                "FILLED",
                "FX-20261201",
                t1,
            ),
            (
                "fx-seed-2",
                DEMO_USER_ID,
                "USD",
                "USDTHB",
                "BUY",
                250.0,
                8550.0,
                34.20,
                34.10,
                0.20,
                25.0,
                "seeded_fallback",
                "FILLED",
                "FX-20261204",
                t2,
            ),
        ]
        conn.executemany(
            """
            INSERT OR IGNORE INTO fx_ledger (
                id, user_id, currency, pair, side, foreign_amount, thb_amount,
                rate_thb, mid_thb, spread_thb, spread_cost_thb, source, status,
                ref_code, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            seed_rows,
        )


def _ensure_user_wallets(conn, user_id: str) -> None:
    """Ensure the user has a SAVE THB wallet and all 5 FCD wallets."""
    now = utc_now_iso()
    conn.execute(
        """
        INSERT OR IGNORE INTO wallets
        (id, user_id, account_type, account_no, currency, balance, interest_rate_pa, accrued_interest, updated_at)
        VALUES (?, ?, 'SAVE', '123-4-56789-0', 'THB', 0.0, 1.5, 0.0, ?)
        """,
        (f"save-thb-{user_id}", user_id, now),
    )
    for ccy in SUPPORTED_CURRENCIES:
        cfg = FX_CONFIG[ccy]
        conn.execute(
            """
            INSERT OR IGNORE INTO wallets
            (id, user_id, account_type, account_no, currency, balance, interest_rate_pa, accrued_interest, updated_at)
            VALUES (?, ?, 'FCD', ?, ?, 0.0, ?, 0.0, ?)
            """,
            (
                f"fcd-{ccy.lower()}-{user_id}",
                user_id,
                str(cfg["account_no"]),
                ccy,
                float(cfg["interest_rate_pa"]),
                now,
            ),
        )


# ---------------------------------------------------------------------------
# Pydantic Models
# ---------------------------------------------------------------------------


class FxRate(BaseModel):
    currency: str
    pair: str
    buy_thb: float
    sell_thb: float
    mid_thb: float
    spread_thb: float
    spread_bps: float
    source: str
    updated_at: str


class FxRatesResponse(BaseModel):
    base: str = "THB"
    rates: List[FxRate]


class CrossRateResponse(BaseModel):
    from_currency: str
    to_currency: str
    pair: str
    mid_rate: float
    buy_rate: float
    sell_rate: float
    source: str
    updated_at: str


class Candle(BaseModel):
    ts: int
    open: float
    high: float
    low: float
    close: float
    volume: Optional[float] = None


class FcdWallet(BaseModel):
    currency: str
    account_no: str
    balance: float
    value_thb: float


class FcdWalletsResponse(BaseModel):
    wallets: List[FcdWallet]
    total_value_thb: float
    save_thb_balance: float


class FxOrderRequest(BaseModel):
    currency: str = Field(default="USD", description="Target foreign currency (USD, JPY, EUR, GBP, SGD)")
    side: str = Field(..., description="BUY or SELL foreign currency against THB")
    amount: float = Field(..., gt=0, description="Amount in the foreign currency")

    @field_validator("currency")
    @classmethod
    def validate_currency(cls, value: str) -> str:
        code = value.strip().upper()
        if code not in SUPPORTED_CURRENCIES:
            raise ValueError(
                f"Unsupported currency '{value}'. Supported currencies: {', '.join(SUPPORTED_CURRENCIES)}"
            )
        return code

    @field_validator("side")
    @classmethod
    def validate_side(cls, value: str) -> str:
        side = value.strip().upper()
        if side not in ("BUY", "SELL"):
            raise ValueError("Invalid side. Must be 'BUY' or 'SELL'.")
        return side


class FxQuoteResponse(BaseModel):
    currency: str
    pair: str
    side: str
    foreign_amount: float
    rate_thb: float
    mid_thb: float
    spread_thb: float
    spread_cost_thb: float
    thb_amount: float
    source: str
    quoted_at: str


class FxOrderResponse(BaseModel):
    id: str
    ref_code: str
    currency: str
    pair: str
    side: str
    amount: float
    foreign_amount: float
    rate_thb: float
    mid_thb: float
    spread_thb: float
    spread_cost_thb: float
    thb_amount: float
    source: str
    status: str
    save_thb_balance: float
    fcd_balance: float
    created_at: str


class FxLedgerEntry(BaseModel):
    id: str
    ref_code: str
    currency: str
    pair: str
    side: str
    foreign_amount: float
    thb_amount: float
    rate_thb: float
    mid_thb: float
    spread_thb: float
    spread_cost_thb: float
    source: str
    status: str
    created_at: str


class FxLedgerResponse(BaseModel):
    items: List[FxLedgerEntry]
    total: int
    limit: int
    offset: int


# ---------------------------------------------------------------------------
# Yahoo Finance live rate & history fetcher with deterministic fallback
# ---------------------------------------------------------------------------


def _live_fetch_disabled() -> bool:
    return os.getenv("KINVEST_FX_DISABLE_LIVE", "false").strip().lower() in (
        "1",
        "true",
        "yes",
    )


def _build_fx_rate(currency: str, mid_thb: float, source: str) -> FxRate:
    cfg = FX_CONFIG[currency]
    precision = int(cfg["precision"])
    half_spread = mid_thb * float(cfg["half_spread_ratio"])
    buy_thb = round(mid_thb + half_spread, precision)
    sell_thb = round(mid_thb - half_spread, precision)
    mid_rounded = round(mid_thb, precision)
    spread_thb = round(buy_thb - sell_thb, precision)
    spread_bps = round((spread_thb / mid_thb) * 10000.0, 2) if mid_thb > 0 else 0.0
    return FxRate(
        currency=currency,
        pair=f"{currency}THB",
        buy_thb=buy_thb,
        sell_thb=sell_thb,
        mid_thb=mid_rounded,
        spread_thb=spread_thb,
        spread_bps=spread_bps,
        source=source,
        updated_at=utc_now_iso(),
    )


def _fetch_yahoo_mid_rate(yahoo_symbol: str) -> Optional[float]:
    if _live_fetch_disabled():
        return None
    url = YAHOO_CHART_URL.format(symbol=yahoo_symbol)
    headers = {"User-Agent": "KInvest-FX-Service/1.0"}
    try:
        with httpx.Client(timeout=YAHOO_TIMEOUT_SECONDS, headers=headers) as client:
            resp = client.get(url, params={"interval": "1d", "range": "5d"})
            resp.raise_for_status()
            payload = resp.json()
        result = payload.get("chart", {}).get("result")
        if not result:
            return None
        meta = result[0].get("meta", {})
        price = meta.get("regularMarketPrice")
        if price is None:
            closes = (
                result[0]
                .get("indicators", {})
                .get("quote", [{}])[0]
                .get("close", [])
            )
            valid = [c for c in closes if isinstance(c, (int, float)) and c > 0]
            price = valid[-1] if valid else None
        if isinstance(price, (int, float)) and price > 0:
            return float(price)
        return None
    except Exception as exc:
        logger.debug("Yahoo Finance rate fetch failed for %s: %s", yahoo_symbol, exc)
        return None


def get_fx_rate(currency: str) -> FxRate:
    code = currency.strip().upper()
    if code not in FX_CONFIG:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported currency '{currency}'. Supported: {', '.join(SUPPORTED_CURRENCIES)}",
        )
    cached = _rate_cache.get(code)
    if isinstance(cached, FxRate):
        return cached

    cfg = FX_CONFIG[code]
    live_mid = _fetch_yahoo_mid_rate(str(cfg["yahoo_symbol"]))
    if live_mid is not None:
        rate = _build_fx_rate(code, live_mid, source="yahoo_finance")
    else:
        rate = _build_fx_rate(code, float(cfg["fallback_mid"]), source="seeded_fallback")

    _rate_cache.set(code, rate, RATE_CACHE_TTL_SECONDS)
    return rate


def get_all_fx_rates() -> List[FxRate]:
    return [get_fx_rate(ccy) for ccy in SUPPORTED_CURRENCIES]


def _resolve_pair(pair: str) -> Tuple[str, str, str, float, int]:
    """Resolve pair string into (normalized_pair, yahoo_symbol, base_ccy, fallback_mid, precision)."""
    cleaned = pair.strip().upper().replace("/", "").replace("-", "")
    if cleaned in SUPPORTED_CURRENCIES:
        cleaned = f"{cleaned}THB"

    if len(cleaned) != 6:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Invalid currency pair '{pair}'. Use pairs like USDTHB, JPYTHB, EURTHB, "
                "GBPTHB, SGDTHB, or cross pairs like EURUSD."
            ),
        )

    base_ccy, quote_ccy = cleaned[:3], cleaned[3:]
    valid_codes = set(SUPPORTED_CURRENCIES) | {"THB"}
    if base_ccy not in valid_codes or quote_ccy not in valid_codes or base_ccy == quote_ccy:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Unsupported currency pair '{pair}'. Supported currencies: "
                f"THB, {', '.join(SUPPORTED_CURRENCIES)}."
            ),
        )

    if quote_ccy == "THB":
        cfg = FX_CONFIG[base_ccy]
        return (
            cleaned,
            str(cfg["yahoo_symbol"]),
            base_ccy,
            float(cfg["fallback_mid"]),
            int(cfg["precision"]),
        )

    if base_ccy == "THB":
        cfg = FX_CONFIG[quote_ccy]
        inv_mid = 1.0 / float(cfg["fallback_mid"])
        return (cleaned, f"THB{quote_ccy}=X", base_ccy, inv_mid, 5)

    # Cross pair (e.g. EURUSD, USDJPY)
    base_thb = float(FX_CONFIG[base_ccy]["fallback_mid"])
    quote_thb = float(FX_CONFIG[quote_ccy]["fallback_mid"])
    cross_mid = base_thb / quote_thb
    precision = 2 if quote_ccy == "JPY" else 4
    return (cleaned, f"{base_ccy}{quote_ccy}=X", base_ccy, cross_mid, precision)


def _fetch_yahoo_history(yahoo_symbol: str, range_key: str, precision: int) -> Optional[List[Candle]]:
    if _live_fetch_disabled():
        return None
    yahoo_range, yahoo_interval, _, _ = RANGE_TO_YAHOO[range_key]
    url = YAHOO_CHART_URL.format(symbol=yahoo_symbol)
    headers = {"User-Agent": "KInvest-FX-Service/1.0"}
    try:
        with httpx.Client(timeout=YAHOO_TIMEOUT_SECONDS, headers=headers) as client:
            resp = client.get(url, params={"interval": yahoo_interval, "range": yahoo_range})
            resp.raise_for_status()
            payload = resp.json()
        result = payload.get("chart", {}).get("result")
        if not result:
            return None
        timestamps = result[0].get("timestamp") or []
        quote = (result[0].get("indicators", {}).get("quote") or [{}])[0]
        opens = quote.get("open") or []
        highs = quote.get("high") or []
        lows = quote.get("low") or []
        closes = quote.get("close") or []
        volumes = quote.get("volume") or []

        candles: List[Candle] = []
        for idx, ts in enumerate(timestamps):
            if idx >= len(closes):
                break
            c = closes[idx]
            if not isinstance(c, (int, float)) or c <= 0:
                continue
            o = opens[idx] if idx < len(opens) and isinstance(opens[idx], (int, float)) and opens[idx] > 0 else c
            h = highs[idx] if idx < len(highs) and isinstance(highs[idx], (int, float)) and highs[idx] > 0 else max(o, c)
            l_val = lows[idx] if idx < len(lows) and isinstance(lows[idx], (int, float)) and lows[idx] > 0 else min(o, c)
            h = max(h, o, c)
            l_val = min(l_val, o, c)
            vol = volumes[idx] if idx < len(volumes) and isinstance(volumes[idx], (int, float)) else None
            candles.append(
                Candle(
                    ts=int(ts),
                    open=round(float(o), precision),
                    high=round(float(h), precision),
                    low=round(float(l_val), precision),
                    close=round(float(c), precision),
                    volume=float(vol) if vol is not None else None,
                )
            )
        return candles if candles else None
    except Exception as exc:
        logger.debug("Yahoo Finance history fetch failed for %s (%s): %s", yahoo_symbol, range_key, exc)
        return None


def _generate_fallback_candles(
    pair: str, range_key: str, anchor_mid: float, precision: int
) -> List[Candle]:
    _, _, num_points, step_seconds = RANGE_TO_YAHOO[range_key]
    seed_bytes = hashlib.sha256(f"{pair}:{range_key}".encode("utf-8")).digest()
    phase = (seed_bytes[0] / 255.0) * math.tau
    now_ts = int(time.time())
    start_ts = now_ts - num_points * step_seconds

    vol_scale = {
        "1D": 0.0025,
        "1W": 0.005,
        "1M": 0.010,
        "3M": 0.018,
        "1Y": 0.032,
        "ALL": 0.055,
    }[range_key]

    # Build a smooth deterministic series ending near anchor_mid.
    raw_closes: List[float] = []
    for i in range(num_points):
        t = i / max(1, num_points - 1)
        wave = (
            math.sin(t * math.tau * 1.5 + phase) * 0.6
            + math.cos(t * math.tau * 3.7 + phase * 1.3) * 0.4
        )
        # Taper wave slightly toward anchor_mid on the final candle
        offset = wave * vol_scale * (1.0 - 0.5 * t)
        raw_closes.append(anchor_mid * (1.0 + offset))

    candles: List[Candle] = []
    prev_close = raw_closes[0]
    for i, close_val in enumerate(raw_closes):
        open_val = prev_close if i > 0 else close_val * (1.0 - vol_scale * 0.08)
        wick = anchor_mid * vol_scale * (0.12 + ((seed_bytes[i % len(seed_bytes)] % 7) * 0.02))
        high_val = max(open_val, close_val) + wick
        low_val = max(1e-6, min(open_val, close_val) - wick)
        candles.append(
            Candle(
                ts=start_ts + i * step_seconds,
                open=round(open_val, precision),
                high=round(high_val, precision),
                low=round(low_val, precision),
                close=round(close_val, precision),
                volume=None,
            )
        )
        prev_close = close_val

    return candles


def get_fx_history(pair: str, range_key: str) -> List[Candle]:
    norm_pair, yahoo_symbol, _, fallback_mid, precision = _resolve_pair(pair)
    cache_key = f"{norm_pair}:{range_key}"
    cached = _history_cache.get(cache_key)
    if isinstance(cached, list):
        return cached

    candles = _fetch_yahoo_history(yahoo_symbol, range_key, precision)
    if not candles:
        candles = _generate_fallback_candles(norm_pair, range_key, fallback_mid, precision)

    _history_cache.set(cache_key, candles, HISTORY_CACHE_TTL_SECONDS)
    return candles


# ---------------------------------------------------------------------------
# FastAPI App
# ---------------------------------------------------------------------------

app = create_app(
    service_name=SERVICE_NAME,
    title="K+ Invest Multi-Currency FX & FCD Wallet Service",
    version="1.0.0",
    port=SERVICE_PORT,
    init_database=True,
)

# Ensure fx_ledger schema and seed rows are created on app startup.
_orig_lifespan = app.router.lifespan_context


def _wrapped_lifespan(fastapi_app):
    from contextlib import asynccontextmanager

    @asynccontextmanager
    async def _cm(a):
        async with _orig_lifespan(a):
            init_fx_db()
            yield

    return _cm(fastapi_app)


app.router.lifespan_context = _wrapped_lifespan


# ---------------------------------------------------------------------------
# /public/fx routes
# ---------------------------------------------------------------------------


@app.get("/public/fx/rates", response_model=FxRatesResponse, tags=["fx-fcd"])
def list_fx_rates() -> FxRatesResponse:
    """Get live THB FX buy/sell rates (USD, JPY, EUR, GBP, SGD) with Yahoo Finance + fallback."""
    return FxRatesResponse(base="THB", rates=get_all_fx_rates())


@app.get("/public/fx/rates/{currency}", response_model=FxRate, tags=["fx-fcd"])
def get_single_fx_rate(currency: str) -> FxRate:
    """Get live THB FX buy/sell rate for a single supported currency."""
    return get_fx_rate(currency)


@app.get("/public/fx/cross", response_model=CrossRateResponse, tags=["fx-fcd"])
def get_cross_rate(
    from_currency: str = Query(default="USD", alias="from"),
    to_currency: str = Query(default="JPY", alias="to"),
) -> CrossRateResponse:
    """Compute cross FX rate between any two supported currencies (including THB)."""
    src = from_currency.strip().upper()
    dst = to_currency.strip().upper()
    valid = set(SUPPORTED_CURRENCIES) | {"THB"}
    if src not in valid or dst not in valid:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported currency in cross pair {src}/{dst}. Supported: THB, {', '.join(SUPPORTED_CURRENCIES)}",
        )
    if src == dst:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Source and target currencies must differ.",
        )

    if src == "THB":
        dst_rate = get_fx_rate(dst)
        mid = 1.0 / dst_rate.mid_thb
        buy = 1.0 / dst_rate.sell_thb
        sell = 1.0 / dst_rate.buy_thb
        source = dst_rate.source
    elif dst == "THB":
        src_rate = get_fx_rate(src)
        mid = src_rate.mid_thb
        buy = src_rate.buy_thb
        sell = src_rate.sell_thb
        source = src_rate.source
    else:
        src_rate = get_fx_rate(src)
        dst_rate = get_fx_rate(dst)
        mid = src_rate.mid_thb / dst_rate.mid_thb
        buy = src_rate.buy_thb / dst_rate.sell_thb
        sell = src_rate.sell_thb / dst_rate.buy_thb
        source = (
            "yahoo_finance"
            if src_rate.source == "yahoo_finance" and dst_rate.source == "yahoo_finance"
            else "seeded_fallback"
        )

    precision = 2 if dst in ("JPY", "THB") else 4
    return CrossRateResponse(
        from_currency=src,
        to_currency=dst,
        pair=f"{src}{dst}",
        mid_rate=round(mid, precision),
        buy_rate=round(buy, precision),
        sell_rate=round(sell, precision),
        source=source,
        updated_at=utc_now_iso(),
    )


@app.get("/public/fx/history", response_model=List[Candle], tags=["fx-fcd"])
def fx_history(
    pair: str = Query(default="USDTHB", description="Currency pair, e.g. USDTHB, EURTHB, EURUSD"),
    range: CandleRange = Query(default="1M"),
) -> List[Candle]:
    """Get historical FX rate candles for a currency pair."""
    return get_fx_history(pair, range)


# ---------------------------------------------------------------------------
# /secure/fcd routes
# ---------------------------------------------------------------------------


@app.get("/secure/fcd/wallets", response_model=FcdWalletsResponse, tags=["fx-fcd"])
def list_fcd_wallets(user: AuthContext = Depends(get_current_user)) -> FcdWalletsResponse:
    """List multi-currency FCD wallets (USD, JPY, EUR, GBP, SGD) with THB valuation."""
    init_fx_db()
    rates = {r.currency: r for r in get_all_fx_rates()}

    with db_session() as conn:
        _ensure_user_wallets(conn, user.user_id)
        rows = conn.execute(
            """
            SELECT currency, account_no, balance
            FROM wallets
            WHERE user_id = ? AND account_type = 'FCD'
            """,
            (user.user_id,),
        ).fetchall()
        save_row = conn.execute(
            """
            SELECT balance FROM wallets
            WHERE user_id = ? AND account_type = 'SAVE' AND currency = 'THB'
            """,
            (user.user_id,),
        ).fetchone()

    row_by_ccy = {r["currency"]: r for r in rows}
    wallets: List[FcdWallet] = []
    total_thb = 0.0
    for ccy in SUPPORTED_CURRENCIES:
        r = row_by_ccy[ccy]
        bal = round(float(r["balance"]), 4 if ccy == "JPY" else 2)
        val_thb = round(bal * rates[ccy].sell_thb, 2)
        total_thb += val_thb
        wallets.append(
            FcdWallet(
                currency=ccy,
                account_no=str(r["account_no"]),
                balance=bal,
                value_thb=val_thb,
            )
        )

    save_balance = round(float(save_row["balance"]), 2) if save_row else 0.0
    return FcdWalletsResponse(
        wallets=wallets,
        total_value_thb=round(total_thb, 2),
        save_thb_balance=save_balance,
    )


@app.get("/secure/fcd/wallets/{currency}", response_model=FcdWallet, tags=["fx-fcd"])
def get_fcd_wallet(
    currency: str, user: AuthContext = Depends(get_current_user)
) -> FcdWallet:
    """Get a single FCD wallet by currency code."""
    code = currency.strip().upper()
    if code not in SUPPORTED_CURRENCIES:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"FCD wallet for currency '{currency}' not found. Supported: {', '.join(SUPPORTED_CURRENCIES)}",
        )
    resp = list_fcd_wallets(user=user)
    for w in resp.wallets:
        if w.currency == code:
            return w
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Wallet not found")


# ---------------------------------------------------------------------------
# /secure/fx routes
# ---------------------------------------------------------------------------


@app.post("/secure/fx/quote", response_model=FxQuoteResponse, tags=["fx-fcd"])
def quote_fx_order(
    req: FxOrderRequest, _user: AuthContext = Depends(get_current_user)
) -> FxQuoteResponse:
    """Preview an FX buy/sell conversion with transparent spread breakdown."""
    fx_rate = get_fx_rate(req.currency)
    if req.side == "BUY":
        applied_rate = fx_rate.buy_thb
        half_spread = round(applied_rate - fx_rate.mid_thb, int(FX_CONFIG[req.currency]["precision"]))
    else:
        applied_rate = fx_rate.sell_thb
        half_spread = round(fx_rate.mid_thb - applied_rate, int(FX_CONFIG[req.currency]["precision"]))

    thb_amount = round(req.amount * applied_rate, 2)
    spread_cost_thb = round(req.amount * half_spread, 2)
    return FxQuoteResponse(
        currency=req.currency,
        pair=fx_rate.pair,
        side=req.side,
        foreign_amount=req.amount,
        rate_thb=applied_rate,
        mid_thb=fx_rate.mid_thb,
        spread_thb=fx_rate.spread_thb,
        spread_cost_thb=spread_cost_thb,
        thb_amount=thb_amount,
        source=fx_rate.source,
        quoted_at=utc_now_iso(),
    )


@app.post("/secure/fx/order", response_model=FxOrderResponse, tags=["fx-fcd"])
def execute_fx_order(
    req: FxOrderRequest, user: AuthContext = Depends(get_current_user)
) -> FxOrderResponse:
    """Buy or sell foreign currency against THB K Save balance."""
    init_fx_db()
    fx_rate = get_fx_rate(req.currency)
    precision = int(FX_CONFIG[req.currency]["precision"])
    now = utc_now_iso()
    order_id = f"fx-{uuid.uuid4().hex[:12]}"
    ref_code = f"FX-{uuid.uuid4().hex[:8].upper()}"

    if req.side == "BUY":
        applied_rate = fx_rate.buy_thb
        half_spread = max(0.0, applied_rate - fx_rate.mid_thb)
    else:
        applied_rate = fx_rate.sell_thb
        half_spread = max(0.0, fx_rate.mid_thb - applied_rate)

    thb_amount = round(req.amount * applied_rate, 2)
    spread_cost_thb = round(req.amount * half_spread, 2)

    with db_session() as conn:
        _ensure_user_wallets(conn, user.user_id)
        save_row = conn.execute(
            """
            SELECT id, balance FROM wallets
            WHERE user_id = ? AND account_type = 'SAVE' AND currency = 'THB'
            """,
            (user.user_id,),
        ).fetchone()
        fcd_row = conn.execute(
            """
            SELECT id, balance FROM wallets
            WHERE user_id = ? AND account_type = 'FCD' AND currency = ?
            """,
            (user.user_id, req.currency),
        ).fetchone()

        save_balance = float(save_row["balance"])
        fcd_balance = float(fcd_row["balance"])

        if req.side == "BUY":
            if thb_amount > save_balance + 1e-9:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=(
                        f"Insufficient THB balance: need {thb_amount:,.2f} THB, "
                        f"available {save_balance:,.2f} THB"
                    ),
                )
            new_save = round(save_balance - thb_amount, 2)
            new_fcd = round(fcd_balance + req.amount, 4 if req.currency == "JPY" else 2)
            txn_title = f"Buy {req.currency} @ {applied_rate:.{precision}f}"
            txn_amount = req.amount
        else:
            if req.amount > fcd_balance + 1e-9:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=(
                        f"Insufficient {req.currency} balance: need {req.amount:,.2f} {req.currency}, "
                        f"available {fcd_balance:,.2f} {req.currency}"
                    ),
                )
            new_save = round(save_balance + thb_amount, 2)
            new_fcd = round(fcd_balance - req.amount, 4 if req.currency == "JPY" else 2)
            txn_title = f"Sell {req.currency} @ {applied_rate:.{precision}f}"
            txn_amount = -req.amount

        conn.execute(
            "UPDATE wallets SET balance = ?, updated_at = ? WHERE id = ?",
            (new_save, now, save_row["id"]),
        )
        conn.execute(
            "UPDATE wallets SET balance = ?, updated_at = ? WHERE id = ?",
            (new_fcd, now, fcd_row["id"]),
        )
        conn.execute(
            """
            INSERT INTO transactions
            (id, user_id, title, account, category, amount, currency, ref_code, created_at)
            VALUES (?, ?, ?, 'FCD', 'FX', ?, ?, ?, ?)
            """,
            (f"txn-{uuid.uuid4().hex[:12]}", user.user_id, txn_title, txn_amount, req.currency, ref_code, now),
        )
        conn.execute(
            """
            INSERT INTO fx_ledger (
                id, user_id, currency, pair, side, foreign_amount, thb_amount,
                rate_thb, mid_thb, spread_thb, spread_cost_thb, source, status,
                ref_code, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'FILLED', ?, ?)
            """,
            (
                order_id,
                user.user_id,
                req.currency,
                fx_rate.pair,
                req.side,
                req.amount,
                thb_amount,
                applied_rate,
                fx_rate.mid_thb,
                fx_rate.spread_thb,
                spread_cost_thb,
                fx_rate.source,
                ref_code,
                now,
            ),
        )

    return FxOrderResponse(
        id=order_id,
        ref_code=ref_code,
        currency=req.currency,
        pair=fx_rate.pair,
        side=req.side,
        amount=req.amount,
        foreign_amount=req.amount,
        rate_thb=applied_rate,
        mid_thb=fx_rate.mid_thb,
        spread_thb=fx_rate.spread_thb,
        spread_cost_thb=spread_cost_thb,
        thb_amount=thb_amount,
        source=fx_rate.source,
        status="FILLED",
        save_thb_balance=new_save,
        fcd_balance=new_fcd,
        created_at=now,
    )


@app.get("/secure/fx/ledger", response_model=FxLedgerResponse, tags=["fx-fcd"])
def get_fx_ledger(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    currency: Optional[str] = Query(default=None),
    side: Optional[str] = Query(default=None),
    user: AuthContext = Depends(get_current_user),
) -> FxLedgerResponse:
    """Get paginated FX conversion ledger entries."""
    init_fx_db()
    clauses = ["user_id = ?"]
    params: List[object] = [user.user_id]

    if currency:
        code = currency.strip().upper()
        if code not in SUPPORTED_CURRENCIES:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Unsupported currency filter '{currency}'. Supported: {', '.join(SUPPORTED_CURRENCIES)}",
            )
        clauses.append("currency = ?")
        params.append(code)

    if side:
        norm_side = side.strip().upper()
        if norm_side not in ("BUY", "SELL"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid side filter. Must be 'BUY' or 'SELL'.",
            )
        clauses.append("side = ?")
        params.append(norm_side)

    where_sql = " AND ".join(clauses)
    with db_session() as conn:
        total_row = conn.execute(
            f"SELECT COUNT(1) AS cnt FROM fx_ledger WHERE {where_sql}",
            params,
        ).fetchone()
        rows = conn.execute(
            f"""
            SELECT id, ref_code, currency, pair, side, foreign_amount, thb_amount,
                   rate_thb, mid_thb, spread_thb, spread_cost_thb, source, status, created_at
            FROM fx_ledger
            WHERE {where_sql}
            ORDER BY created_at DESC, rowid DESC
            LIMIT ? OFFSET ?
            """,
            [*params, limit, offset],
        ).fetchall()

    items = [
        FxLedgerEntry(
            id=str(r["id"]),
            ref_code=str(r["ref_code"]),
            currency=str(r["currency"]),
            pair=str(r["pair"]),
            side=str(r["side"]),
            foreign_amount=float(r["foreign_amount"]),
            thb_amount=float(r["thb_amount"]),
            rate_thb=float(r["rate_thb"]),
            mid_thb=float(r["mid_thb"]),
            spread_thb=float(r["spread_thb"]),
            spread_cost_thb=float(r["spread_cost_thb"]),
            source=str(r["source"]),
            status=str(r["status"]),
            created_at=str(r["created_at"]),
        )
        for r in rows
    ]
    return FxLedgerResponse(
        items=items,
        total=int(total_row["cnt"]) if total_row else 0,
        limit=limit,
        offset=offset,
    )


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=SERVICE_PORT)
