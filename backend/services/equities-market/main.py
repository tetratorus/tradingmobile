"""K+ Invest US & Thai Equities, Live Quotes & Candles Microservice (port 8004)."""

from __future__ import annotations

import asyncio
import hashlib
import logging
import os
import random
import sys
import threading
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional, Tuple

import httpx
from fastapi import Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

# Ensure repository root is importable when running `uvicorn main:app` directly.
_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from backend.shared import (  # noqa: E402
    AuthContext,
    create_app,
    db_session,
    get_current_user,
    init_db,
    utc_now_iso,
)

logger = logging.getLogger("kinvest.equities_market")

SERVICE_NAME = "equities-market"
SERVICE_PORT = 8004

CandleRange = Literal["1D", "1W", "1M", "3M", "1Y", "ALL"]
MarketCode = Literal["US", "TH"]
OrderSide = Literal["BUY", "SELL"]
OrderType = Literal["MARKET", "LIMIT"]

US_MIN_ORDER_USD = 1.50
TH_BOARD_LOT_SIZE = 100

QUOTE_CACHE_TTL_SECONDS = 60.0
CANDLE_CACHE_TTL_SECONDS = 300.0
YAHOO_TIMEOUT_SECONDS = 2.5

YAHOO_CHART_URL = "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
YAHOO_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json",
}

RANGE_TO_YAHOO: Dict[str, Tuple[str, str, int, int]] = {
    # range_key: (yf_range, yf_interval, fallback_count, step_seconds)
    "1D": ("1d", "15m", 26, 15 * 60),
    "1W": ("5d", "1h", 35, 60 * 60),
    "1M": ("1mo", "1d", 22, 24 * 60 * 60),
    "3M": ("3mo", "1d", 65, 24 * 60 * 60),
    "1Y": ("1y", "1wk", 52, 7 * 24 * 60 * 60),
    "ALL": ("5y", "1mo", 60, 30 * 24 * 60 * 60),
}


@dataclass(frozen=True)
class EquityMeta:
    symbol: str
    name: str
    market: MarketCode
    currency: Literal["USD", "THB"]
    yahoo_symbol: str
    fallback_price: float
    fallback_prev_close: float
    fallback_volume: float


EQUITY_UNIVERSE: Dict[str, EquityMeta] = {
    # US fractional stocks (USD)
    "AAPL": EquityMeta("AAPL", "Apple Inc.", "US", "USD", "AAPL", 231.40, 228.85, 48_520_000),
    "NVDA": EquityMeta("NVDA", "NVIDIA Corp.", "US", "USD", "NVDA", 142.85, 137.90, 215_400_000),
    "TSLA": EquityMeta("TSLA", "Tesla Inc.", "US", "USD", "TSLA", 352.10, 341.20, 94_180_000),
    "MSFT": EquityMeta("MSFT", "Microsoft Corp.", "US", "USD", "MSFT", 441.20, 438.10, 21_340_000),
    "VOO": EquityMeta("VOO", "Vanguard S&P 500 ETF", "US", "USD", "VOO", 548.30, 544.95, 5_820_000),
    "AMZN": EquityMeta("AMZN", "Amazon.com Inc.", "US", "USD", "AMZN", 212.60, 209.40, 38_910_000),
    "GOOGL": EquityMeta("GOOGL", "Alphabet Inc.", "US", "USD", "GOOGL", 176.45, 178.10, 26_750_000),
    "META": EquityMeta("META", "Meta Platforms Inc.", "US", "USD", "META", 598.30, 590.15, 14_620_000),
    # Thai SET stocks (THB, 100-share board lots)
    "KBANK": EquityMeta("KBANK", "Kasikornbank PCL", "TH", "THB", "KBANK.BK", 152.00, 150.50, 9_450_000),
    "PTT": EquityMeta("PTT", "PTT PCL", "TH", "THB", "PTT.BK", 32.75, 32.50, 42_100_000),
    "CPALL": EquityMeta("CPALL", "CP ALL PCL", "TH", "THB", "CPALL.BK", 58.50, 59.25, 24_800_000),
    "AOT": EquityMeta("AOT", "Airports of Thailand", "TH", "THB", "AOT.BK", 61.25, 60.00, 18_300_000),
    "DELTA": EquityMeta(
        "DELTA", "Delta Electronics (Thailand) PCL", "TH", "THB", "DELTA.BK", 148.50, 143.00, 15_600_000
    ),
    "ADVANC": EquityMeta(
        "ADVANC", "Advanced Info Service PCL", "TH", "THB", "ADVANC.BK", 284.00, 281.00, 4_120_000
    ),
    "SCB": EquityMeta("SCB", "SCB X PCL", "TH", "THB", "SCB.BK", 114.50, 115.50, 8_940_000),
    "BDMS": EquityMeta(
        "BDMS", "Bangkok Dusit Medical Services PCL", "TH", "THB", "BDMS.BK", 26.75, 26.25, 31_400_000
    ),
}

PROMO_BANNERS: List[Dict[str, str]] = [
    {
        "id": "banner-us-fractional",
        "title": "US stocks from 50 THB",
        "body": "Fractional shares, zero commission promo",
        "tag": "US",
    },
    {
        "id": "banner-ksave",
        "title": "Save 1.5% p.a.",
        "body": "K Save account, no minimum",
        "tag": "SAVE",
    },
    {
        "id": "banner-gold",
        "title": "Gold 99.99%",
        "body": "Buy from 100 THB, redeem physical bars",
        "tag": "GOLD",
    },
    {
        "id": "banner-set-bluechip",
        "title": "Thai SET Blue Chips",
        "body": "Trade KBANK, PTT, AOT & DELTA in 100-share board lots",
        "tag": "TH",
    },
]

MARKET_NEWS_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS market_news (
    id TEXT PRIMARY KEY,
    symbol TEXT NOT NULL,
    market TEXT NOT NULL,
    title TEXT NOT NULL,
    summary TEXT NOT NULL,
    source TEXT NOT NULL,
    url TEXT NOT NULL,
    sentiment TEXT NOT NULL DEFAULT 'NEUTRAL',
    published_at TEXT NOT NULL
);
"""

SEED_NEWS: List[Tuple[str, str, str, str, str, str, str, str, int]] = [
    (
        "news-nvda-1",
        "NVDA",
        "US",
        "NVIDIA AI data-center demand beats Wall Street estimates",
        "Hyperscaler capex for Blackwell GPUs continues to accelerate into the new fiscal quarter.",
        "K+ Research",
        "https://kinvest.th/insight/news/nvda-ai-demand",
        "POSITIVE",
        1,
    ),
    (
        "news-aapl-1",
        "AAPL",
        "US",
        "Apple Services revenue reaches record high on global installed base",
        "Recurring App Store and iCloud subscriptions lift gross margins ahead of flagship refresh.",
        "Bloomberg Markets",
        "https://kinvest.th/insight/news/aapl-services-record",
        "POSITIVE",
        2,
    ),
    (
        "news-kbank-1",
        "KBANK",
        "TH",
        "Kasikornbank reports resilient net interest margin and digital wealth growth",
        "K+ Invest retail AUM climbs steadily as Thai investors diversify into US equities and FCD.",
        "SET Insight",
        "https://kinvest.th/insight/news/kbank-nim-digital",
        "POSITIVE",
        3,
    ),
    (
        "news-delta-1",
        "DELTA",
        "TH",
        "Delta Thailand leads SET tech rally on AI server power-supply orders",
        "Export orders for high-efficiency data-center power modules drive strong quarterly volume.",
        "Bangkok Biz News",
        "https://kinvest.th/insight/news/delta-ai-power",
        "POSITIVE",
        4,
    ),
    (
        "news-tsla-1",
        "TSLA",
        "US",
        "Tesla energy storage deployments hit quarterly milestone",
        "Megapack deliveries expand utility-scale revenue alongside FSD software updates.",
        "Reuters",
        "https://kinvest.th/insight/news/tsla-energy-storage",
        "POSITIVE",
        5,
    ),
    (
        "news-aot-1",
        "AOT",
        "TH",
        "Airports of Thailand international passenger traffic surges in peak season",
        "Suvarnabhumi and Don Mueang arrivals top pre-holiday forecasts on regional tourism rebound.",
        "SET Insight",
        "https://kinvest.th/insight/news/aot-passenger-surge",
        "POSITIVE",
        6,
    ),
    (
        "news-ptt-1",
        "PTT",
        "TH",
        "PTT maintains steady dividend yield outlook amid stable LNG prices",
        "Integrated gas and petrochemicals margins stabilize as domestic industrial demand recovers.",
        "K+ Research",
        "https://kinvest.th/insight/news/ptt-dividend-outlook",
        "NEUTRAL",
        7,
    ),
    (
        "news-msft-1",
        "MSFT",
        "US",
        "Microsoft Azure AI workloads lift cloud backlog to new high",
        "Enterprise Copilot adoption deepens across Fortune 500 financial and healthcare customers.",
        "CNBC",
        "https://kinvest.th/insight/news/msft-azure-ai",
        "POSITIVE",
        8,
    ),
    (
        "news-cpall-1",
        "CPALL",
        "TH",
        "CP ALL expands high-margin ready-to-eat lines across 7-Eleven Thailand",
        "Same-store sales growth remains supported by urban foot traffic and tourist spending.",
        "Kaohoon",
        "https://kinvest.th/insight/news/cpall-sss-growth",
        "NEUTRAL",
        9,
    ),
    (
        "news-voo-1",
        "VOO",
        "US",
        "S&P 500 ETF inflows strengthen as retail investors favor low-cost indexing",
        "Broad US large-cap earnings breadth supports steady DCA allocations into VOO.",
        "K+ Research",
        "https://kinvest.th/insight/news/voo-etf-inflows",
        "POSITIVE",
        10,
    ),
    (
        "news-advanc-1",
        "ADVANC",
        "TH",
        "AIS posts higher ARPU from 5G postpaid upgrades and fiber broadband",
        "Disciplined capex and enterprise cloud partnerships underpin cash-flow visibility.",
        "SET Insight",
        "https://kinvest.th/insight/news/advanc-5g-arpu",
        "POSITIVE",
        11,
    ),
    (
        "news-bdms-1",
        "BDMS",
        "TH",
        "BDMS international patient revenue rises on medical tourism demand",
        "Flagship Bangkok hospitals report higher utilization across specialty centers.",
        "Bangkok Biz News",
        "https://kinvest.th/insight/news/bdms-medical-tourism",
        "POSITIVE",
        12,
    ),
]


# -------------------- Pydantic Models --------------------


class AssetModel(BaseModel):
    symbol: str
    name: str
    market: MarketCode
    currency: Literal["USD", "THB"]
    price: float
    prev_close: float
    change_pct: float
    volume: Optional[float] = None
    source: str = "fallback"


class CandleModel(BaseModel):
    ts: int
    open: float
    high: float
    low: float
    close: float
    volume: Optional[float] = None


class NewsItemModel(BaseModel):
    id: str
    symbol: str
    market: str
    title: str
    summary: str
    source: str
    url: str
    sentiment: str
    published_at: str


class BannerModel(BaseModel):
    id: str
    title: str
    body: str
    tag: str


class UsOrderRequest(BaseModel):
    symbol: str = Field(..., min_length=1, max_length=12)
    side: OrderSide
    order_type: OrderType = "MARKET"
    amount_usd: float = Field(..., description="Notional USD amount (minimum 1.50 USD)")
    limit_price: Optional[float] = Field(default=None, description="Required for LIMIT orders")


class ThOrderRequest(BaseModel):
    symbol: str = Field(..., min_length=1, max_length=12)
    side: OrderSide
    order_type: OrderType = "MARKET"
    qty: int = Field(..., description="Share quantity (strict multiple of 100)")
    limit_price: Optional[float] = Field(default=None, description="Required for LIMIT orders")


class OrderModel(BaseModel):
    id: str
    symbol: str
    market: MarketCode
    side: OrderSide
    order_type: OrderType
    qty: float
    price: float
    amount: float
    currency: Literal["USD", "THB"]
    status: str
    created_at: str


class WatchlistMutationResponse(BaseModel):
    symbol: str
    watched: bool
    asset: Optional[AssetModel] = None


# -------------------- TTL Cache & Market Data --------------------


class _TTLCache:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._store: Dict[str, Tuple[float, Any]] = {}

    def get(self, key: str) -> Optional[Any]:
        now = time.monotonic()
        with self._lock:
            entry = self._store.get(key)
            if entry is None:
                return None
            expires_at, value = entry
            if now >= expires_at:
                self._store.pop(key, None)
                return None
            return value

    def set(self, key: str, value: Any, ttl_seconds: float) -> None:
        with self._lock:
            self._store[key] = (time.monotonic() + ttl_seconds, value)

    def clear(self) -> None:
        with self._lock:
            self._store.clear()


_CACHE = _TTLCache()


def _offline_mode_enabled() -> bool:
    return os.getenv("KINVEST_MARKET_OFFLINE", "false").strip().lower() in ("1", "true", "yes")


def _compute_change_pct(price: float, prev_close: float) -> float:
    if prev_close <= 0:
        return 0.0
    return round(((price - prev_close) / prev_close) * 100.0, 2)


def _fallback_quote(meta: EquityMeta) -> AssetModel:
    return AssetModel(
        symbol=meta.symbol,
        name=meta.name,
        market=meta.market,
        currency=meta.currency,
        price=meta.fallback_price,
        prev_close=meta.fallback_prev_close,
        change_pct=_compute_change_pct(meta.fallback_price, meta.fallback_prev_close),
        volume=meta.fallback_volume,
        source="fallback",
    )


def _generate_fallback_candles(meta: EquityMeta, range_key: CandleRange) -> List[CandleModel]:
    """Deterministic realistic OHLCV series ending at the asset's fallback price."""
    _, _, count, step_seconds = RANGE_TO_YAHOO[range_key]
    seed_bytes = hashlib.sha256(f"{meta.symbol}:{range_key}:kinvest-v1".encode("utf-8")).digest()
    rng = random.Random(int.from_bytes(seed_bytes[:8], "big"))

    # Anchor to the start of the current hour so timestamps are clean and monotonic.
    now_ts = int(time.time())
    end_ts = now_ts - (now_ts % 60)
    start_ts = end_ts - (count - 1) * step_seconds

    vol_by_range = {
        "1D": 0.0045,
        "1W": 0.008,
        "1M": 0.015,
        "3M": 0.018,
        "1Y": 0.032,
        "ALL": 0.055,
    }
    step_vol = vol_by_range[range_key]

    # Build a normalized random walk backwards from target price so final close == fallback_price.
    closes: List[float] = [meta.fallback_price]
    for _ in range(count - 1):
        pct_move = rng.gauss(0.0005, step_vol)
        prev_price = max(0.5, closes[-1] / (1.0 + pct_move))
        closes.append(prev_price)
    closes.reverse()

    candles: List[CandleModel] = []
    decimals = 2
    base_vol = max(10_000.0, meta.fallback_volume / max(1, count))
    for idx, close_px in enumerate(closes):
        open_px = closes[idx - 1] if idx > 0 else close_px * (1.0 + rng.uniform(-step_vol * 0.4, step_vol * 0.4))
        wick_up = abs(rng.gauss(0.0, step_vol * 0.45))
        wick_dn = abs(rng.gauss(0.0, step_vol * 0.45))
        high_px = max(open_px, close_px) * (1.0 + wick_up)
        low_px = max(0.01, min(open_px, close_px) * (1.0 - wick_dn))
        volume = round(base_vol * rng.uniform(0.65, 1.45), 0)

        o = round(open_px, decimals)
        c = round(close_px, decimals)
        h = round(max(high_px, o, c), decimals)
        l_px = round(min(low_px, o, c), decimals)

        candles.append(
            CandleModel(
                ts=start_ts + idx * step_seconds,
                open=o,
                high=h,
                low=l_px,
                close=c,
                volume=volume,
            )
        )

    return candles


async def _fetch_yahoo_chart(
    yahoo_symbol: str, yf_range: str, yf_interval: str
) -> Optional[Dict[str, Any]]:
    """Fetch chart JSON from Yahoo Finance public API with strict timeout."""
    if _offline_mode_enabled():
        return None
    url = YAHOO_CHART_URL.format(symbol=yahoo_symbol)
    params = {"range": yf_range, "interval": yf_interval}
    timeout = httpx.Timeout(YAHOO_TIMEOUT_SECONDS, connect=min(1.5, YAHOO_TIMEOUT_SECONDS))
    try:
        async with httpx.AsyncClient(timeout=timeout, headers=YAHOO_HEADERS) as client:
            resp = await client.get(url, params=params)
            if resp.status_code != 200:
                logger.debug("Yahoo Finance %s returned HTTP %s", yahoo_symbol, resp.status_code)
                return None
            payload = resp.json()
            results = (payload.get("chart") or {}).get("result") or []
            if not results:
                return None
            return results[0]
    except Exception as exc:
        logger.debug("Yahoo Finance fetch failed for %s: %s", yahoo_symbol, exc)
        return None


def _parse_quote_from_yahoo(meta: EquityMeta, result: Dict[str, Any]) -> Optional[AssetModel]:
    chart_meta = result.get("meta") or {}
    raw_price = chart_meta.get("regularMarketPrice")
    raw_prev = chart_meta.get("chartPreviousClose") or chart_meta.get("previousClose")
    if raw_price is None:
        return None
    try:
        price = round(float(raw_price), 2)
        prev_close = round(float(raw_prev), 2) if raw_prev is not None else meta.fallback_prev_close
        if price <= 0:
            return None
        raw_vol = chart_meta.get("regularMarketVolume")
        volume = float(raw_vol) if raw_vol is not None else meta.fallback_volume
        return AssetModel(
            symbol=meta.symbol,
            name=meta.name,
            market=meta.market,
            currency=meta.currency,
            price=price,
            prev_close=prev_close,
            change_pct=_compute_change_pct(price, prev_close),
            volume=volume,
            source="yahoo_finance",
        )
    except (TypeError, ValueError):
        return None


def _parse_candles_from_yahoo(result: Dict[str, Any]) -> List[CandleModel]:
    timestamps = result.get("timestamp") or []
    indicators = (result.get("indicators") or {}).get("quote") or []
    if not timestamps or not indicators:
        return []
    quote = indicators[0] or {}
    opens = quote.get("open") or []
    highs = quote.get("high") or []
    lows = quote.get("low") or []
    closes = quote.get("close") or []
    volumes = quote.get("volume") or []

    candles: List[CandleModel] = []
    n = min(len(timestamps), len(opens), len(highs), len(lows), len(closes))
    for i in range(n):
        o, h, l_px, c = opens[i], highs[i], lows[i], closes[i]
        if None in (o, h, l_px, c):
            continue
        try:
            o_f = round(float(o), 2)
            h_f = round(float(h), 2)
            l_f = round(float(l_px), 2)
            c_f = round(float(c), 2)
            if min(o_f, h_f, l_f, c_f) <= 0:
                continue
            h_f = max(h_f, o_f, c_f)
            l_f = min(l_f, o_f, c_f)
            vol_raw = volumes[i] if i < len(volumes) else None
            vol_f = float(vol_raw) if vol_raw is not None else 0.0
            candles.append(
                CandleModel(
                    ts=int(timestamps[i]),
                    open=o_f,
                    high=h_f,
                    low=l_f,
                    close=c_f,
                    volume=vol_f,
                )
            )
        except (TypeError, ValueError):
            continue
    return candles


def _get_equity_meta(symbol: str) -> EquityMeta:
    norm = symbol.strip().upper()
    meta = EQUITY_UNIVERSE.get(norm)
    if meta is None:
        supported = ", ".join(sorted(EQUITY_UNIVERSE.keys()))
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Unknown equity symbol '{symbol}'. Supported symbols: {supported}",
        )
    return meta


async def get_live_quote(symbol: str) -> AssetModel:
    meta = _get_equity_meta(symbol)
    cache_key = f"quote:{meta.symbol}"
    cached = _CACHE.get(cache_key)
    if cached is not None:
        return cached

    result = await _fetch_yahoo_chart(meta.yahoo_symbol, "1d", "15m")
    asset = _parse_quote_from_yahoo(meta, result) if result else None
    if asset is None:
        asset = _fallback_quote(meta)

    _CACHE.set(cache_key, asset, QUOTE_CACHE_TTL_SECONDS)
    return asset


async def get_live_candles(symbol: str, range_key: CandleRange) -> List[CandleModel]:
    meta = _get_equity_meta(symbol)
    cache_key = f"candles:{meta.symbol}:{range_key}"
    cached = _CACHE.get(cache_key)
    if cached is not None:
        return cached

    yf_range, yf_interval, _, _ = RANGE_TO_YAHOO[range_key]
    result = await _fetch_yahoo_chart(meta.yahoo_symbol, yf_range, yf_interval)
    candles = _parse_candles_from_yahoo(result) if result else []
    if not candles:
        candles = _generate_fallback_candles(meta, range_key)

    _CACHE.set(cache_key, candles, CANDLE_CACHE_TTL_SECONDS)
    return candles


# -------------------- Database Helpers --------------------


def ensure_service_tables() -> None:
    """Ensure core K+ Invest tables and market_news seed exist idempotently."""
    init_db()
    base_time = datetime.now(timezone.utc)
    with db_session() as conn:
        conn.executescript(MARKET_NEWS_SCHEMA_SQL)
        existing = conn.execute("SELECT COUNT(*) AS cnt FROM market_news").fetchone()
        if existing is not None and existing["cnt"] > 0:
            return
        rows = [
            (
                nid,
                sym,
                mkt,
                title,
                summary,
                src,
                url,
                sentiment,
                (base_time - timedelta(hours=hours_ago)).isoformat(),
            )
            for nid, sym, mkt, title, summary, src, url, sentiment, hours_ago in SEED_NEWS
        ]
        conn.executemany(
            """
            INSERT OR IGNORE INTO market_news
            (id, symbol, market, title, summary, source, url, sentiment, published_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            rows,
        )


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


def _is_limit_marketable(side: OrderSide, limit_price: float, market_price: float) -> bool:
    if side == "BUY":
        return limit_price >= market_price
    return limit_price <= market_price


# -------------------- FastAPI Application --------------------


app = create_app(
    service_name=SERVICE_NAME,
    title="US & Thai Equities, Live Quotes & Candles Service",
    version="1.0.0",
    port=SERVICE_PORT,
    init_database=True,
)


# -------------------- /public/market Routes --------------------


@app.get("/public/market/assets", response_model=List[AssetModel], tags=["equities-market"])
async def list_market_assets(
    market: Optional[MarketCode] = Query(default=None, description="Filter by market: US or TH"),
) -> List[AssetModel]:
    metas = [
        m for m in EQUITY_UNIVERSE.values() if market is None or m.market == market
    ]
    quotes = await asyncio.gather(*(get_live_quote(m.symbol) for m in metas))
    return list(quotes)


@app.get("/public/market/assets/{symbol}", response_model=AssetModel, tags=["equities-market"])
async def get_market_asset(symbol: str) -> AssetModel:
    return await get_live_quote(symbol)


@app.get("/public/market/candles/{symbol}", response_model=List[CandleModel], tags=["equities-market"])
async def get_market_candles(
    symbol: str,
    range: CandleRange = Query(default="1M", description="Candle range: 1D, 1W, 1M, 3M, 1Y, ALL"),
) -> List[CandleModel]:
    return await get_live_candles(symbol, range)


@app.get("/public/market/trending", response_model=List[AssetModel], tags=["equities-market"])
async def get_trending_assets(
    limit: int = Query(default=8, ge=1, le=16, description="Maximum trending movers to return"),
) -> List[AssetModel]:
    quotes = await asyncio.gather(*(get_live_quote(sym) for sym in EQUITY_UNIVERSE))
    ranked = sorted(quotes, key=lambda a: abs(a.change_pct), reverse=True)
    return ranked[:limit]


@app.get("/public/market/news", response_model=List[NewsItemModel], tags=["equities-market"])
def get_market_news(
    symbol: Optional[str] = Query(default=None, description="Optional equity symbol filter"),
    limit: int = Query(default=10, ge=1, le=50),
) -> List[NewsItemModel]:
    ensure_service_tables()
    with db_session() as conn:
        if symbol:
            norm = symbol.strip().upper()
            rows = conn.execute(
                """
                SELECT id, symbol, market, title, summary, source, url, sentiment, published_at
                FROM market_news
                WHERE symbol = ?
                ORDER BY published_at DESC
                LIMIT ?
                """,
                (norm, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT id, symbol, market, title, summary, source, url, sentiment, published_at
                FROM market_news
                ORDER BY published_at DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
    return [NewsItemModel(**dict(r)) for r in rows]


@app.get("/public/market/banners", response_model=List[BannerModel], tags=["equities-market"])
def get_market_banners() -> List[BannerModel]:
    return [BannerModel(**b) for b in PROMO_BANNERS]


# -------------------- /secure/stock-order Routes --------------------


@app.post("/secure/stock-order/us", response_model=OrderModel, tags=["equities-market"])
async def place_us_stock_order(
    payload: UsOrderRequest,
    user: AuthContext = Depends(get_current_user),
) -> OrderModel:
    meta = _get_equity_meta(payload.symbol)
    if meta.market != "US":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Symbol '{meta.symbol}' is a Thai SET stock; use POST /secure/stock-order/th instead.",
        )

    if payload.amount_usd < US_MIN_ORDER_USD:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Minimum US stock order is {US_MIN_ORDER_USD:.2f} USD (~50 THB).",
        )

    quote = await get_live_quote(meta.symbol)
    if payload.order_type == "LIMIT":
        if payload.limit_price is None or payload.limit_price <= 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="A positive limit_price is required for LIMIT orders.",
            )
        exec_price = round(float(payload.limit_price), 2)
        order_status = (
            "FILLED" if _is_limit_marketable(payload.side, exec_price, quote.price) else "OPEN"
        )
    else:
        exec_price = quote.price
        order_status = "FILLED"

    amount_usd = round(float(payload.amount_usd), 2)
    qty = round(amount_usd / exec_price, 6)
    now = utc_now_iso()
    order_id = f"ord-us-{uuid.uuid4().hex[:10]}"

    ensure_service_tables()
    with db_session() as conn:
        wallet = conn.execute(
            """
            SELECT id, balance FROM wallets
            WHERE user_id = ? AND account_type = 'FCD' AND currency = 'USD'
            """,
            (user.user_id,),
        ).fetchone()
        if wallet is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="FCD USD wallet not found for user.",
            )

        if order_status == "FILLED":
            if payload.side == "BUY":
                if amount_usd > float(wallet["balance"]) + 1e-9:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail=(
                            f"Insufficient USD balance ({wallet['balance']:.2f} USD available). "
                            "Exchange THB to USD first."
                        ),
                    )
                conn.execute(
                    "UPDATE wallets SET balance = balance - ?, updated_at = ? WHERE id = ?",
                    (amount_usd, now, wallet["id"]),
                )
                existing_h = conn.execute(
                    "SELECT id, qty, cost FROM holdings WHERE user_id = ? AND symbol = ?",
                    (user.user_id, meta.symbol),
                ).fetchone()
                if existing_h is None:
                    conn.execute(
                        """
                        INSERT INTO holdings (user_id, symbol, market, currency, qty, cost, updated_at)
                        VALUES (?, ?, 'US', 'USD', ?, ?, ?)
                        """,
                        (user.user_id, meta.symbol, qty, amount_usd, now),
                    )
                else:
                    conn.execute(
                        "UPDATE holdings SET qty = ?, cost = ?, updated_at = ? WHERE id = ?",
                        (
                            round(float(existing_h["qty"]) + qty, 6),
                            round(float(existing_h["cost"]) + amount_usd, 2),
                            now,
                            existing_h["id"],
                        ),
                    )
                # Mark K+ mission m2 ("Place your first US stock order") done.
                conn.execute(
                    "UPDATE missions SET done = 1 WHERE user_id = ? AND id = 'm2'",
                    (user.user_id,),
                )
            else:
                existing_h = conn.execute(
                    "SELECT id, qty, cost FROM holdings WHERE user_id = ? AND symbol = ?",
                    (user.user_id, meta.symbol),
                ).fetchone()
                held_qty = float(existing_h["qty"]) if existing_h is not None else 0.0
                if existing_h is None or held_qty + 1e-6 < qty:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail=f"Not enough {meta.symbol} shares to sell ({held_qty:.4f} held, {qty:.4f} requested).",
                    )
                new_qty = held_qty - qty
                if new_qty < 1e-6:
                    conn.execute("DELETE FROM holdings WHERE id = ?", (existing_h["id"],))
                else:
                    old_cost = float(existing_h["cost"])
                    new_cost = round(old_cost * (new_qty / held_qty), 2)
                    conn.execute(
                        "UPDATE holdings SET qty = ?, cost = ?, updated_at = ? WHERE id = ?",
                        (round(new_qty, 6), new_cost, now, existing_h["id"]),
                    )
                conn.execute(
                    "UPDATE wallets SET balance = balance + ?, updated_at = ? WHERE id = ?",
                    (amount_usd, now, wallet["id"]),
                )

            txn_title = f"{'Buy' if payload.side == 'BUY' else 'Sell'} {meta.symbol} {qty:.4f} sh"
            txn_amount = -amount_usd if payload.side == "BUY" else amount_usd
            conn.execute(
                """
                INSERT INTO transactions
                (id, user_id, title, account, category, amount, currency, ref_code, created_at)
                VALUES (?, ?, ?, 'INVEST', 'STOCK_ORDER', ?, 'USD', ?, ?)
                """,
                (f"txn-{uuid.uuid4().hex[:10]}", user.user_id, txn_title, txn_amount, order_id, now),
            )
        else:
            # Validate capacity even for resting OPEN limit orders.
            if payload.side == "BUY" and amount_usd > float(wallet["balance"]) + 1e-9:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Insufficient USD balance to place limit buy order.",
                )
            if payload.side == "SELL":
                existing_h = conn.execute(
                    "SELECT qty FROM holdings WHERE user_id = ? AND symbol = ?",
                    (user.user_id, meta.symbol),
                ).fetchone()
                held_qty = float(existing_h["qty"]) if existing_h is not None else 0.0
                if held_qty + 1e-6 < qty:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail=f"Not enough {meta.symbol} shares to place limit sell order.",
                    )

        conn.execute(
            """
            INSERT INTO orders
            (id, user_id, symbol, market, side, order_type, qty, price, amount, currency, status, created_at)
            VALUES (?, ?, ?, 'US', ?, ?, ?, ?, ?, 'USD', ?, ?)
            """,
            (
                order_id,
                user.user_id,
                meta.symbol,
                payload.side,
                payload.order_type,
                qty,
                exec_price,
                amount_usd,
                order_status,
                now,
            ),
        )

    return OrderModel(
        id=order_id,
        symbol=meta.symbol,
        market="US",
        side=payload.side,
        order_type=payload.order_type,
        qty=qty,
        price=exec_price,
        amount=amount_usd,
        currency="USD",
        status=order_status,
        created_at=now,
    )


@app.post("/secure/stock-order/th", response_model=OrderModel, tags=["equities-market"])
async def place_th_stock_order(
    payload: ThOrderRequest,
    user: AuthContext = Depends(get_current_user),
) -> OrderModel:
    meta = _get_equity_meta(payload.symbol)
    if meta.market != "TH":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Symbol '{meta.symbol}' is a US stock; use POST /secure/stock-order/us instead.",
        )

    if payload.qty <= 0 or payload.qty % TH_BOARD_LOT_SIZE != 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Thai SET stocks trade strictly in board lots of {TH_BOARD_LOT_SIZE} shares "
                f"(received {payload.qty})."
            ),
        )

    quote = await get_live_quote(meta.symbol)
    if payload.order_type == "LIMIT":
        if payload.limit_price is None or payload.limit_price <= 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="A positive limit_price is required for LIMIT orders.",
            )
        exec_price = round(float(payload.limit_price), 2)
        order_status = (
            "FILLED" if _is_limit_marketable(payload.side, exec_price, quote.price) else "OPEN"
        )
    else:
        exec_price = quote.price
        order_status = "FILLED"

    qty = float(payload.qty)
    amount_thb = round(qty * exec_price, 2)
    now = utc_now_iso()
    order_id = f"ord-th-{uuid.uuid4().hex[:10]}"

    ensure_service_tables()
    with db_session() as conn:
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
                detail="K Save THB wallet not found for user.",
            )

        if order_status == "FILLED":
            if payload.side == "BUY":
                if amount_thb > float(wallet["balance"]) + 1e-9:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail=f"Insufficient THB balance ({wallet['balance']:.2f} THB available).",
                    )
                conn.execute(
                    "UPDATE wallets SET balance = balance - ?, updated_at = ? WHERE id = ?",
                    (amount_thb, now, wallet["id"]),
                )
                existing_h = conn.execute(
                    "SELECT id, qty, cost FROM holdings WHERE user_id = ? AND symbol = ?",
                    (user.user_id, meta.symbol),
                ).fetchone()
                if existing_h is None:
                    conn.execute(
                        """
                        INSERT INTO holdings (user_id, symbol, market, currency, qty, cost, updated_at)
                        VALUES (?, ?, 'TH', 'THB', ?, ?, ?)
                        """,
                        (user.user_id, meta.symbol, qty, amount_thb, now),
                    )
                else:
                    conn.execute(
                        "UPDATE holdings SET qty = ?, cost = ?, updated_at = ? WHERE id = ?",
                        (
                            float(existing_h["qty"]) + qty,
                            round(float(existing_h["cost"]) + amount_thb, 2),
                            now,
                            existing_h["id"],
                        ),
                    )
            else:
                existing_h = conn.execute(
                    "SELECT id, qty, cost FROM holdings WHERE user_id = ? AND symbol = ?",
                    (user.user_id, meta.symbol),
                ).fetchone()
                held_qty = float(existing_h["qty"]) if existing_h is not None else 0.0
                if existing_h is None or held_qty < qty:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail=f"Not enough {meta.symbol} shares to sell ({int(held_qty)} held, {int(qty)} requested).",
                    )
                new_qty = held_qty - qty
                if new_qty <= 0:
                    conn.execute("DELETE FROM holdings WHERE id = ?", (existing_h["id"],))
                else:
                    old_cost = float(existing_h["cost"])
                    new_cost = round(old_cost * (new_qty / held_qty), 2)
                    conn.execute(
                        "UPDATE holdings SET qty = ?, cost = ?, updated_at = ? WHERE id = ?",
                        (new_qty, new_cost, now, existing_h["id"]),
                    )
                conn.execute(
                    "UPDATE wallets SET balance = balance + ?, updated_at = ? WHERE id = ?",
                    (amount_thb, now, wallet["id"]),
                )

            txn_title = f"{'Buy' if payload.side == 'BUY' else 'Sell'} {meta.symbol} {int(qty)} sh"
            txn_amount = -amount_thb if payload.side == "BUY" else amount_thb
            conn.execute(
                """
                INSERT INTO transactions
                (id, user_id, title, account, category, amount, currency, ref_code, created_at)
                VALUES (?, ?, ?, 'INVEST', 'STOCK_ORDER', ?, 'THB', ?, ?)
                """,
                (f"txn-{uuid.uuid4().hex[:10]}", user.user_id, txn_title, txn_amount, order_id, now),
            )
        else:
            if payload.side == "BUY" and amount_thb > float(wallet["balance"]) + 1e-9:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Insufficient THB balance to place limit buy order.",
                )
            if payload.side == "SELL":
                existing_h = conn.execute(
                    "SELECT qty FROM holdings WHERE user_id = ? AND symbol = ?",
                    (user.user_id, meta.symbol),
                ).fetchone()
                held_qty = float(existing_h["qty"]) if existing_h is not None else 0.0
                if held_qty < qty:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail=f"Not enough {meta.symbol} shares to place limit sell order.",
                    )

        conn.execute(
            """
            INSERT INTO orders
            (id, user_id, symbol, market, side, order_type, qty, price, amount, currency, status, created_at)
            VALUES (?, ?, ?, 'TH', ?, ?, ?, ?, ?, 'THB', ?, ?)
            """,
            (
                order_id,
                user.user_id,
                meta.symbol,
                payload.side,
                payload.order_type,
                qty,
                exec_price,
                amount_thb,
                order_status,
                now,
            ),
        )

    return OrderModel(
        id=order_id,
        symbol=meta.symbol,
        market="TH",
        side=payload.side,
        order_type=payload.order_type,
        qty=qty,
        price=exec_price,
        amount=amount_thb,
        currency="THB",
        status=order_status,
        created_at=now,
    )


@app.get("/secure/stock-order/orders", response_model=List[OrderModel], tags=["equities-market"])
def list_stock_orders(
    market: Optional[MarketCode] = Query(default=None),
    symbol: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    user: AuthContext = Depends(get_current_user),
) -> List[OrderModel]:
    ensure_service_tables()
    clauses = ["user_id = ?", "market IN ('US', 'TH')"]
    params: List[Any] = [user.user_id]
    if market:
        clauses.append("market = ?")
        params.append(market)
    if symbol:
        clauses.append("symbol = ?")
        params.append(symbol.strip().upper())
    params.append(limit)
    sql = f"""
        SELECT id, symbol, market, side, order_type, qty, price, amount, currency, status, created_at
        FROM orders
        WHERE {' AND '.join(clauses)}
        ORDER BY created_at DESC, rowid DESC
        LIMIT ?
    """
    with db_session() as conn:
        rows = conn.execute(sql, params).fetchall()
    return [_row_to_order(r) for r in rows]


# -------------------- /secure/watchlist Routes --------------------


@app.get("/secure/watchlist", response_model=List[AssetModel], tags=["equities-market"])
async def get_watchlist(
    user: AuthContext = Depends(get_current_user),
) -> List[AssetModel]:
    ensure_service_tables()
    with db_session() as conn:
        rows = conn.execute(
            "SELECT symbol FROM watchlist WHERE user_id = ? ORDER BY created_at ASC",
            (user.user_id,),
        ).fetchall()
    symbols = [r["symbol"] for r in rows if r["symbol"] in EQUITY_UNIVERSE]
    if not symbols:
        return []
    quotes = await asyncio.gather(*(get_live_quote(sym) for sym in symbols))
    return list(quotes)


@app.post(
    "/secure/watchlist/{symbol}",
    response_model=WatchlistMutationResponse,
    tags=["equities-market"],
)
async def add_to_watchlist(
    symbol: str,
    user: AuthContext = Depends(get_current_user),
) -> WatchlistMutationResponse:
    meta = _get_equity_meta(symbol)
    ensure_service_tables()
    with db_session() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO watchlist (user_id, symbol, created_at) VALUES (?, ?, ?)",
            (user.user_id, meta.symbol, utc_now_iso()),
        )
    quote = await get_live_quote(meta.symbol)
    return WatchlistMutationResponse(symbol=meta.symbol, watched=True, asset=quote)


@app.delete(
    "/secure/watchlist/{symbol}",
    response_model=WatchlistMutationResponse,
    tags=["equities-market"],
)
def remove_from_watchlist(
    symbol: str,
    user: AuthContext = Depends(get_current_user),
) -> WatchlistMutationResponse:
    meta = _get_equity_meta(symbol)
    ensure_service_tables()
    with db_session() as conn:
        conn.execute(
            "DELETE FROM watchlist WHERE user_id = ? AND symbol = ?",
            (user.user_id, meta.symbol),
        )
    return WatchlistMutationResponse(symbol=meta.symbol, watched=False, asset=None)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=SERVICE_PORT)
