"""Digital Gold 99.99% Trading Service (FastAPI, port 8006).

Routes:
- GET  /health
- GET  /public/gold/price
- GET  /public/gold/candles
- GET  /secure/gold/holding
- POST /secure/gold/trade
- GET  /secure/gold/trades
- POST /secure/gold/redeem
- GET  /secure/gold/redemptions
"""

from __future__ import annotations

import logging
import math
import os
import random
import sys
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Literal, Optional
from uuid import uuid4

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

import httpx
from fastapi import Depends, HTTPException, Query, status
from pydantic import BaseModel, Field, field_validator

from backend.shared import (
    DEMO_USER_ID,
    AuthContext,
    create_app,
    db_session,
    get_current_user,
    init_db,
    resolve_db_path,
    utc_now_iso,
)

logger = logging.getLogger("kinvest.gold")

SERVICE_NAME = "gold"
SERVICE_TITLE = "Digital Gold 99.99% Trading Service"
SERVICE_PORT = 8006

GOLD_SYMBOL = "GOLD"
GOLD_NAME = "Gold 99.99% (per gram)"
TROY_OUNCE_GRAMS = 31.1034768
SPREAD_RATE = 0.0025  # 0.25% half-spread around mid price
MIN_TRADE_THB = 100.0

SEED_GOLD_PRICE_THB = 2985.00
SEED_PREV_CLOSE_THB = 2972.50
SEED_USD_THB = 34.15
SEED_SPOT_USD_OZ = round(SEED_GOLD_PRICE_THB * TROY_OUNCE_GRAMS / SEED_USD_THB, 2)

YAHOO_CHART_URL = "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
YAHOO_TIMEOUT_SECONDS = 2.5
PRICE_CACHE_TTL_SECONDS = 30.0
CANDLE_CACHE_TTL_SECONDS = 60.0

CandleRange = Literal["1D", "1W", "1M", "3M", "1Y", "ALL"]
TradeSide = Literal["BUY", "SELL"]
RedemptionPartner = Literal["MTS", "YLG"]

RANGE_CONFIG: dict[str, tuple[str, str, int, int, float]] = {
    # range: (yf_range, yf_interval, fallback_points, step_seconds, step_vol)
    "1D": ("1d", "15m", 32, 15 * 60, 0.0018),
    "1W": ("5d", "1h", 40, 3600, 0.0032),
    "1M": ("1mo", "1d", 30, 86400, 0.0065),
    "3M": ("3mo", "1d", 65, 86400, 0.0075),
    "1Y": ("1y", "1d", 90, 4 * 86400, 0.0110),
    "ALL": ("5y", "1wk", 120, 14 * 86400, 0.0150),
}

PARTNER_INFO: dict[str, dict[str, object]] = {
    "MTS": {
        "name": "MTS Gold (Mae Thong Suk)",
        "branches": [
            "Yaowarat Flagship",
            "CentralWorld",
            "Siam Paragon",
            "Central Ladprao",
            "Central Chiangmai",
        ],
    },
    "YLG": {
        "name": "YLG Bullion International",
        "branches": [
            "Sathorn HQ",
            "Silom Complex",
            "Central Rama 9",
            "ICONSIAM",
            "The Mall Bangkapi",
        ],
    },
}

_cache_lock = threading.RLock()
_price_cache: Optional[tuple[float, "GoldPrice"]] = None
_candles_cache: dict[str, tuple[float, list["Candle"]]] = {}

_seed_lock = threading.RLock()
_seeded_db_paths: set[str] = set()


# ---------------------------------------------------------------------------
# Pydantic Models
# ---------------------------------------------------------------------------


class GoldPrice(BaseModel):
    symbol: str = GOLD_SYMBOL
    name: str = GOLD_NAME
    price_thb_per_gram: float
    buy_price: float
    sell_price: float
    prev_close: float
    change_pct: float
    spot_usd_oz: Optional[float] = None
    usd_thb: Optional[float] = None
    source: str
    updated_at: str


class Candle(BaseModel):
    ts: int
    open: float
    high: float
    low: float
    close: float
    volume: Optional[float] = None


class GoldHoldingResponse(BaseModel):
    symbol: str = GOLD_SYMBOL
    name: str = GOLD_NAME
    grams: float
    avg_cost_thb_per_gram: float
    cost_thb: float
    price_thb_per_gram: float
    buy_price: float
    sell_price: float
    value_thb: float
    pnl_thb: float
    pnl_pct: float
    save_balance_thb: float
    currency: str = "THB"
    updated_at: str


class GoldTradeRequest(BaseModel):
    side: TradeSide
    amount_thb: Optional[float] = Field(default=None, description="Trade value in THB (min 100 THB)")
    grams: Optional[float] = Field(default=None, description="Trade quantity in grams (value min 100 THB)")


class GoldTradeRecord(BaseModel):
    id: str
    symbol: str = GOLD_SYMBOL
    market: str = "GOLD"
    side: TradeSide
    order_type: str = "MARKET"
    qty: float
    grams: float
    price: float
    price_thb_per_gram: float
    amount: float
    amount_thb: float
    currency: str = "THB"
    status: str = "FILLED"
    created_at: str


class GoldTradeResponse(GoldTradeRecord):
    holding_grams: float
    save_balance_thb: float


class GoldRedeemRequest(BaseModel):
    grams: float = Field(..., gt=0, description="Physical gold weight in grams to redeem")
    partner: RedemptionPartner
    branch: str = Field(..., min_length=1, max_length=120, description="Partner pickup branch name")

    @field_validator("branch")
    @classmethod
    def _strip_branch(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Branch name must not be empty")
        return cleaned


class GoldRedemptionRecord(BaseModel):
    id: str
    grams: float
    partner: RedemptionPartner
    partner_name: str
    branch: str
    status: str
    ref_code: str
    created_at: str


class GoldRedemptionResponse(GoldRedemptionRecord):
    remaining_grams: float


# ---------------------------------------------------------------------------
# Cache & Market Data Helpers
# ---------------------------------------------------------------------------


def clear_market_cache() -> None:
    """Clear in-memory market price and candle caches (useful for tests)."""
    with _cache_lock:
        global _price_cache
        _price_cache = None
        _candles_cache.clear()


def _live_market_enabled() -> bool:
    return os.getenv("KINVEST_GOLD_LIVE", "true").strip().lower() not in ("0", "false", "no")


def _fetch_yahoo_chart(symbol: str, yf_range: str, yf_interval: str) -> Optional[dict]:
    """Fetch chart payload from Yahoo Finance with a strict short timeout."""
    if not _live_market_enabled():
        return None
    url = YAHOO_CHART_URL.format(symbol=symbol)
    params = {"range": yf_range, "interval": yf_interval}
    headers = {"User-Agent": "Mozilla/5.0 (compatible; KInvestGold/1.0)"}
    try:
        with httpx.Client(timeout=YAHOO_TIMEOUT_SECONDS, headers=headers) as client:
            resp = client.get(url, params=params)
            resp.raise_for_status()
            payload = resp.json()
        results = payload.get("chart", {}).get("result")
        if not results or not isinstance(results, list):
            return None
        return results[0]
    except Exception as exc:
        logger.debug("Yahoo Finance fetch failed for %s: %s", symbol, exc)
        return None


def _build_seed_price() -> GoldPrice:
    mid = SEED_GOLD_PRICE_THB
    prev = SEED_PREV_CLOSE_THB
    change_pct = round(((mid - prev) / prev) * 100.0, 2)
    return GoldPrice(
        symbol=GOLD_SYMBOL,
        name=GOLD_NAME,
        price_thb_per_gram=mid,
        buy_price=round(mid * (1.0 + SPREAD_RATE), 2),
        sell_price=round(mid * (1.0 - SPREAD_RATE), 2),
        prev_close=prev,
        change_pct=change_pct,
        spot_usd_oz=SEED_SPOT_USD_OZ,
        usd_thb=SEED_USD_THB,
        source="seed_fallback",
        updated_at=utc_now_iso(),
    )


def _extract_meta_price(meta: dict) -> tuple[Optional[float], Optional[float]]:
    price = meta.get("regularMarketPrice")
    prev = meta.get("chartPreviousClose") or meta.get("previousClose") or price
    try:
        p = float(price)
        pc = float(prev)
        if not (math.isfinite(p) and math.isfinite(pc) and p > 0 and pc > 0):
            return None, None
        return p, pc
    except (TypeError, ValueError):
        return None, None


def get_gold_price(force_refresh: bool = False) -> GoldPrice:
    """Return live THB/g gold spot price from Yahoo Finance (GC=F + THB=X) or seeded fallback."""
    global _price_cache
    now = time.monotonic()
    with _cache_lock:
        if not force_refresh and _price_cache is not None:
            cached_at, cached_price = _price_cache
            if now - cached_at < PRICE_CACHE_TTL_SECONDS:
                return cached_price

    gold_chart = _fetch_yahoo_chart("GC=F", "5d", "1d")
    fx_chart = _fetch_yahoo_chart("THB=X", "5d", "1d") if gold_chart is not None else None

    result: Optional[GoldPrice] = None
    if gold_chart is not None and fx_chart is not None:
        spot_usd_oz, prev_usd_oz = _extract_meta_price(gold_chart.get("meta", {}))
        usd_thb, prev_usd_thb = _extract_meta_price(fx_chart.get("meta", {}))
        if (
            spot_usd_oz is not None
            and prev_usd_oz is not None
            and usd_thb is not None
            and prev_usd_thb is not None
            and spot_usd_oz > 100.0
            and usd_thb > 10.0
        ):
            mid = round((spot_usd_oz * usd_thb) / TROY_OUNCE_GRAMS, 2)
            prev = round((prev_usd_oz * prev_usd_thb) / TROY_OUNCE_GRAMS, 2)
            change_pct = round(((mid - prev) / prev) * 100.0, 2) if prev > 0 else 0.0
            result = GoldPrice(
                symbol=GOLD_SYMBOL,
                name=GOLD_NAME,
                price_thb_per_gram=mid,
                buy_price=round(mid * (1.0 + SPREAD_RATE), 2),
                sell_price=round(mid * (1.0 - SPREAD_RATE), 2),
                prev_close=prev,
                change_pct=change_pct,
                spot_usd_oz=round(spot_usd_oz, 2),
                usd_thb=round(usd_thb, 4),
                source="yahoo_finance",
                updated_at=utc_now_iso(),
            )

    if result is None:
        result = _build_seed_price()

    with _cache_lock:
        _price_cache = (time.monotonic(), result)
    return result


def _generate_fallback_candles(range_key: CandleRange, anchor_close: float) -> list[Candle]:
    """Generate deterministic realistic OHLC candles ending at anchor_close."""
    _, _, count, step_seconds, vol = RANGE_CONFIG[range_key]
    rng = random.Random(f"kinvest-gold-candles-{range_key}")

    # Build a backward random walk so the final candle closes exactly at anchor_close.
    closes = [anchor_close]
    for _ in range(count - 1):
        drift = rng.uniform(-vol, vol)
        prev_c = max(500.0, closes[-1] / (1.0 + drift))
        closes.append(prev_c)
    closes.reverse()

    now_ts = int(time.time())
    aligned_end = now_ts - (now_ts % max(60, min(step_seconds, 3600)))
    start_ts = aligned_end - (count - 1) * step_seconds

    candles: list[Candle] = []
    for idx, close_px in enumerate(closes):
        open_px = closes[idx - 1] if idx > 0 else close_px * (1.0 + rng.uniform(-vol * 0.4, vol * 0.4))
        wick_up = abs(rng.gauss(0, vol * 0.45)) * close_px
        wick_dn = abs(rng.gauss(0, vol * 0.45)) * close_px
        high_px = max(open_px, close_px) + wick_up
        low_px = max(100.0, min(open_px, close_px) - wick_dn)
        candles.append(
            Candle(
                ts=start_ts + idx * step_seconds,
                open=round(open_px, 2),
                high=round(high_px, 2),
                low=round(low_px, 2),
                close=round(close_px, 2),
                volume=round(rng.uniform(120.0, 950.0), 2),
            )
        )
    return candles


def _parse_yahoo_candles(chart: dict, usd_thb: float) -> list[Candle]:
    timestamps = chart.get("timestamp") or []
    indicators = chart.get("indicators", {}).get("quote") or []
    if not timestamps or not indicators:
        return []
    quote = indicators[0]
    opens = quote.get("open") or []
    highs = quote.get("high") or []
    lows = quote.get("low") or []
    closes = quote.get("close") or []
    volumes = quote.get("volume") or []

    factor = usd_thb / TROY_OUNCE_GRAMS
    candles: list[Candle] = []
    for idx, ts in enumerate(timestamps):
        if idx >= len(opens) or idx >= len(highs) or idx >= len(lows) or idx >= len(closes):
            continue
        o, h, l, c = opens[idx], highs[idx], lows[idx], closes[idx]
        if any(v is None for v in (ts, o, h, l, c)):
            continue
        try:
            o_thb = round(float(o) * factor, 2)
            h_thb = round(float(h) * factor, 2)
            l_thb = round(float(l) * factor, 2)
            c_thb = round(float(c) * factor, 2)
            if min(o_thb, h_thb, l_thb, c_thb) <= 0:
                continue
            high_fixed = max(o_thb, h_thb, l_thb, c_thb)
            low_fixed = min(o_thb, h_thb, l_thb, c_thb)
            vol = float(volumes[idx]) if idx < len(volumes) and volumes[idx] is not None else None
            candles.append(
                Candle(
                    ts=int(ts),
                    open=o_thb,
                    high=high_fixed,
                    low=low_fixed,
                    close=c_thb,
                    volume=vol,
                )
            )
        except (TypeError, ValueError):
            continue
    return candles


def get_gold_candles(range_key: CandleRange) -> list[Candle]:
    """Return historical gold OHLC candles in THB/g with TTL cache and deterministic fallback."""
    now = time.monotonic()
    with _cache_lock:
        cached = _candles_cache.get(range_key)
        if cached is not None and (now - cached[0]) < CANDLE_CACHE_TTL_SECONDS:
            return cached[1]

    yf_range, yf_interval, _, _, _ = RANGE_CONFIG[range_key]
    spot = get_gold_price()
    usd_thb = spot.usd_thb or SEED_USD_THB

    candles: list[Candle] = []
    chart = _fetch_yahoo_chart("GC=F", yf_range, yf_interval)
    if chart is not None:
        candles = _parse_yahoo_candles(chart, usd_thb)

    if len(candles) < 2:
        candles = _generate_fallback_candles(range_key, spot.price_thb_per_gram)

    with _cache_lock:
        _candles_cache[range_key] = (time.monotonic(), candles)
    return candles


# ---------------------------------------------------------------------------
# Database Seeding & Queries
# ---------------------------------------------------------------------------


def _ensure_seeded() -> None:
    """Idempotently initialize shared tables and seed realistic gold history."""
    db_key = str(resolve_db_path())
    with _seed_lock:
        if db_key in _seeded_db_paths:
            return
        init_db()
        now = datetime.now(timezone.utc)
        with db_session() as conn:
            order_count = conn.execute(
                "SELECT COUNT(1) FROM orders WHERE user_id = ? AND market = 'GOLD'",
                (DEMO_USER_ID,),
            ).fetchone()[0]
            if order_count == 0:
                seed_orders = [
                    (
                        "gld-seed-1",
                        DEMO_USER_ID,
                        GOLD_SYMBOL,
                        "GOLD",
                        "BUY",
                        "MARKET",
                        2.0,
                        2960.00,
                        5920.00,
                        "THB",
                        "FILLED",
                        (now - timedelta(days=21)).isoformat(),
                    ),
                    (
                        "gld-seed-2",
                        DEMO_USER_ID,
                        GOLD_SYMBOL,
                        "GOLD",
                        "BUY",
                        "MARKET",
                        1.25,
                        3025.00,
                        3781.25,
                        "THB",
                        "FILLED",
                        (now - timedelta(days=7)).isoformat(),
                    ),
                ]
                conn.executemany(
                    """
                    INSERT OR IGNORE INTO orders
                    (id, user_id, symbol, market, side, order_type, qty, price, amount, currency, status, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    seed_orders,
                )

            redemption_count = conn.execute(
                "SELECT COUNT(1) FROM gold_redemptions WHERE user_id = ?",
                (DEMO_USER_ID,),
            ).fetchone()[0]
            if redemption_count == 0:
                conn.execute(
                    """
                    INSERT OR IGNORE INTO gold_redemptions
                    (id, user_id, grams, partner, branch, status, ref_code, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        "rdm-seed-1",
                        DEMO_USER_ID,
                        1.0,
                        "MTS",
                        "Yaowarat Flagship",
                        "COMPLETED",
                        "RDM-MTS-88412",
                        (now - timedelta(days=14)).isoformat(),
                    ),
                )
        _seeded_db_paths.add(db_key)


def _get_save_balance(conn, user_id: str) -> float:
    row = conn.execute(
        "SELECT balance FROM wallets WHERE user_id = ? AND account_type = 'SAVE' AND currency = 'THB'",
        (user_id,),
    ).fetchone()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="K Save THB wallet not found for user",
        )
    return float(row["balance"])


def _get_gold_holding_row(conn, user_id: str) -> tuple[float, float, str]:
    row = conn.execute(
        "SELECT qty, cost, updated_at FROM holdings WHERE user_id = ? AND symbol = ?",
        (user_id, GOLD_SYMBOL),
    ).fetchone()
    if row is None:
        return 0.0, 0.0, utc_now_iso()
    return float(row["qty"]), float(row["cost"]), str(row["updated_at"])


# ---------------------------------------------------------------------------
# FastAPI Application & Endpoints
# ---------------------------------------------------------------------------

app = create_app(
    service_name=SERVICE_NAME,
    title=SERVICE_TITLE,
    version="1.0.0",
    port=SERVICE_PORT,
)


@app.get("/public/gold/price", response_model=GoldPrice, tags=["gold"])
def public_gold_price() -> GoldPrice:
    """Get live Digital Gold 99.99% spot price in THB/gram with cached/seeded fallback."""
    return get_gold_price()


@app.get("/public/gold/candles", response_model=list[Candle], tags=["gold"])
def public_gold_candles(
    range: CandleRange = Query(default="1M", description="Timeframe: 1D, 1W, 1M, 3M, 1Y, ALL"),
) -> list[Candle]:
    """Get historical Digital Gold 99.99% OHLC candles in THB/gram."""
    return get_gold_candles(range)


@app.get("/secure/gold/holding", response_model=GoldHoldingResponse, tags=["gold"])
def secure_gold_holding(user: AuthContext = Depends(get_current_user)) -> GoldHoldingResponse:
    """Get customer Digital Gold 99.99% holding in grams, THB valuation, and P&L."""
    _ensure_seeded()
    quote = get_gold_price()
    with db_session() as conn:
        grams, cost_thb, updated_at = _get_gold_holding_row(conn, user.user_id)
        save_balance = _get_save_balance(conn, user.user_id)

    grams = round(grams, 6)
    cost_thb = round(cost_thb, 2)
    avg_cost = round(cost_thb / grams, 2) if grams > 1e-9 else 0.0
    value_thb = round(grams * quote.price_thb_per_gram, 2)
    pnl_thb = round(value_thb - cost_thb, 2)
    pnl_pct = round((pnl_thb / cost_thb) * 100.0, 2) if cost_thb > 1e-9 else 0.0

    return GoldHoldingResponse(
        grams=grams,
        avg_cost_thb_per_gram=avg_cost,
        cost_thb=cost_thb,
        price_thb_per_gram=quote.price_thb_per_gram,
        buy_price=quote.buy_price,
        sell_price=quote.sell_price,
        value_thb=value_thb,
        pnl_thb=pnl_thb,
        pnl_pct=pnl_pct,
        save_balance_thb=round(save_balance, 2),
        updated_at=updated_at,
    )


@app.post("/secure/gold/trade", response_model=GoldTradeResponse, tags=["gold"])
def secure_gold_trade(
    payload: GoldTradeRequest,
    user: AuthContext = Depends(get_current_user),
) -> GoldTradeResponse:
    """Buy or sell Digital Gold 99.99% by THB amount or grams (minimum 100 THB)."""
    _ensure_seeded()

    if payload.amount_thb is None and payload.grams is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Provide either amount_thb or grams to trade gold",
        )
    if payload.amount_thb is not None and payload.grams is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Provide only one of amount_thb or grams, not both",
        )

    quote = get_gold_price()
    exec_price = quote.buy_price if payload.side == "BUY" else quote.sell_price

    if payload.amount_thb is not None:
        if payload.amount_thb <= 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="amount_thb must be greater than 0",
            )
        amount_thb = round(float(payload.amount_thb), 2)
        grams = round(amount_thb / exec_price, 6)
    else:
        assert payload.grams is not None
        if payload.grams <= 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="grams must be greater than 0",
            )
        grams = round(float(payload.grams), 6)
        amount_thb = round(grams * exec_price, 2)

    if amount_thb < MIN_TRADE_THB:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Minimum gold order is {MIN_TRADE_THB:.0f} THB",
        )

    now = utc_now_iso()
    order_id = f"gld-{uuid4().hex[:10]}"
    txn_id = f"txn-{uuid4().hex[:10]}"

    with db_session() as conn:
        save_balance = _get_save_balance(conn, user.user_id)
        current_grams, current_cost, _ = _get_gold_holding_row(conn, user.user_id)

        if payload.side == "BUY":
            if amount_thb > save_balance + 1e-6:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Insufficient THB balance in K Save (available: {save_balance:.2f} THB, required: {amount_thb:.2f} THB)",
                )
            new_save_balance = round(save_balance - amount_thb, 2)
            new_grams = round(current_grams + grams, 6)
            new_cost = round(current_cost + amount_thb, 2)
        else:
            if grams > current_grams + 1e-6:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Insufficient gold holding to sell (available: {current_grams:.4f} g, requested: {grams:.4f} g)",
                )
            new_save_balance = round(save_balance + amount_thb, 2)
            remaining = max(0.0, current_grams - grams)
            if remaining < 1e-6:
                new_grams = 0.0
                new_cost = 0.0
            else:
                cost_reduction = current_cost * (grams / current_grams) if current_grams > 0 else 0.0
                new_grams = round(remaining, 6)
                new_cost = round(max(0.0, current_cost - cost_reduction), 2)

        conn.execute(
            """
            UPDATE wallets
            SET balance = ?, updated_at = ?
            WHERE user_id = ? AND account_type = 'SAVE' AND currency = 'THB'
            """,
            (new_save_balance, now, user.user_id),
        )

        conn.execute(
            """
            INSERT INTO holdings (user_id, symbol, market, currency, qty, cost, updated_at)
            VALUES (?, ?, 'GOLD', 'THB', ?, ?, ?)
            ON CONFLICT(user_id, symbol) DO UPDATE SET
                qty = excluded.qty,
                cost = excluded.cost,
                updated_at = excluded.updated_at
            """,
            (user.user_id, GOLD_SYMBOL, new_grams, new_cost, now),
        )

        conn.execute(
            """
            INSERT INTO orders
            (id, user_id, symbol, market, side, order_type, qty, price, amount, currency, status, created_at)
            VALUES (?, ?, ?, 'GOLD', ?, 'MARKET', ?, ?, ?, 'THB', 'FILLED', ?)
            """,
            (order_id, user.user_id, GOLD_SYMBOL, payload.side, grams, exec_price, amount_thb, now),
        )

        txn_title = f"{'Buy' if payload.side == 'BUY' else 'Sell'} gold {grams:.4f} g"
        txn_amount = -amount_thb if payload.side == "BUY" else amount_thb
        conn.execute(
            """
            INSERT INTO transactions
            (id, user_id, title, account, category, amount, currency, ref_code, created_at)
            VALUES (?, ?, ?, 'INVEST', 'GOLD', ?, 'THB', ?, ?)
            """,
            (txn_id, user.user_id, txn_title, txn_amount, order_id, now),
        )

        if payload.side == "BUY":
            conn.execute(
                "UPDATE missions SET done = 1 WHERE id = 'm4' AND user_id = ?",
                (user.user_id,),
            )

    return GoldTradeResponse(
        id=order_id,
        side=payload.side,
        qty=grams,
        grams=grams,
        price=exec_price,
        price_thb_per_gram=exec_price,
        amount=amount_thb,
        amount_thb=amount_thb,
        created_at=now,
        holding_grams=new_grams,
        save_balance_thb=new_save_balance,
    )


@app.get("/secure/gold/trades", response_model=list[GoldTradeRecord], tags=["gold"])
def secure_gold_trades(
    limit: int = Query(default=50, ge=1, le=200),
    user: AuthContext = Depends(get_current_user),
) -> list[GoldTradeRecord]:
    """List Digital Gold 99.99% trade history."""
    _ensure_seeded()
    with db_session() as conn:
        rows = conn.execute(
            """
            SELECT id, symbol, market, side, order_type, qty, price, amount, currency, status, created_at
            FROM orders
            WHERE user_id = ? AND market = 'GOLD'
            ORDER BY created_at DESC, rowid DESC
            LIMIT ?
            """,
            (user.user_id, limit),
        ).fetchall()

    return [
        GoldTradeRecord(
            id=row["id"],
            symbol=row["symbol"],
            market=row["market"],
            side=row["side"],
            order_type=row["order_type"],
            qty=float(row["qty"]),
            grams=float(row["qty"]),
            price=float(row["price"]),
            price_thb_per_gram=float(row["price"]),
            amount=float(row["amount"]),
            amount_thb=float(row["amount"]),
            currency=row["currency"],
            status=row["status"],
            created_at=row["created_at"],
        )
        for row in rows
    ]


@app.post("/secure/gold/redeem", response_model=GoldRedemptionResponse, tags=["gold"])
def secure_gold_redeem(
    payload: GoldRedeemRequest,
    user: AuthContext = Depends(get_current_user),
) -> GoldRedemptionResponse:
    """Request physical gold bar redemption at a partner branch (MTS / YLG)."""
    _ensure_seeded()
    grams = round(float(payload.grams), 6)
    now = utc_now_iso()
    redemption_id = f"rdm-{uuid4().hex[:10]}"
    ref_code = f"RDM-{payload.partner}-{uuid4().hex[:6].upper()}"
    txn_id = f"txn-{uuid4().hex[:10]}"

    with db_session() as conn:
        current_grams, current_cost, _ = _get_gold_holding_row(conn, user.user_id)
        if grams > current_grams + 1e-6:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Insufficient gold holding for redemption (available: {current_grams:.4f} g, requested: {grams:.4f} g)",
            )

        remaining = max(0.0, current_grams - grams)
        if remaining < 1e-6:
            new_grams = 0.0
            new_cost = 0.0
        else:
            cost_reduction = current_cost * (grams / current_grams) if current_grams > 0 else 0.0
            new_grams = round(remaining, 6)
            new_cost = round(max(0.0, current_cost - cost_reduction), 2)

        conn.execute(
            """
            UPDATE holdings
            SET qty = ?, cost = ?, updated_at = ?
            WHERE user_id = ? AND symbol = ?
            """,
            (new_grams, new_cost, now, user.user_id, GOLD_SYMBOL),
        )

        conn.execute(
            """
            INSERT INTO gold_redemptions
            (id, user_id, grams, partner, branch, status, ref_code, created_at)
            VALUES (?, ?, ?, ?, ?, 'PENDING', ?, ?)
            """,
            (redemption_id, user.user_id, grams, payload.partner, payload.branch, ref_code, now),
        )

        conn.execute(
            """
            INSERT INTO transactions
            (id, user_id, title, account, category, amount, currency, ref_code, created_at)
            VALUES (?, ?, ?, 'INVEST', 'GOLD_REDEMPTION', 0.0, 'THB', ?, ?)
            """,
            (
                txn_id,
                user.user_id,
                f"Redeem gold {grams:.4f} g ({payload.partner} - {payload.branch})",
                ref_code,
                now,
            ),
        )

    return GoldRedemptionResponse(
        id=redemption_id,
        grams=grams,
        partner=payload.partner,
        partner_name=str(PARTNER_INFO[payload.partner]["name"]),
        branch=payload.branch,
        status="PENDING",
        ref_code=ref_code,
        created_at=now,
        remaining_grams=new_grams,
    )


@app.get("/secure/gold/redemptions", response_model=list[GoldRedemptionRecord], tags=["gold"])
def secure_gold_redemptions(
    limit: int = Query(default=50, ge=1, le=200),
    user: AuthContext = Depends(get_current_user),
) -> list[GoldRedemptionRecord]:
    """List physical gold redemption requests."""
    _ensure_seeded()
    with db_session() as conn:
        rows = conn.execute(
            """
            SELECT id, grams, partner, branch, status, ref_code, created_at
            FROM gold_redemptions
            WHERE user_id = ?
            ORDER BY created_at DESC, rowid DESC
            LIMIT ?
            """,
            (user.user_id, limit),
        ).fetchall()

    return [
        GoldRedemptionRecord(
            id=row["id"],
            grams=float(row["grams"]),
            partner=row["partner"],
            partner_name=str(PARTNER_INFO.get(row["partner"], {}).get("name", row["partner"])),
            branch=row["branch"],
            status=row["status"],
            ref_code=row["ref_code"],
            created_at=row["created_at"],
        )
        for row in rows
    ]
