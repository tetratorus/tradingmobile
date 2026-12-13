"""Portfolio Ledger, Guru Portfolios, Missions & API Audit Service (port 8008)."""

from __future__ import annotations

import json
import os
import sys
import time
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional, Tuple

import httpx
from fastapi import Depends, FastAPI, HTTPException, Query, status
from pydantic import BaseModel, Field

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

SERVICE_NAME = "portfolio-social"
SERVICE_TITLE = "Portfolio Ledger, Guru Portfolios, Missions & API Audit Service"
SERVICE_PORT = 8008

MarketType = Literal["US", "TH", "FUND", "GOLD"]

# Reference asset catalog matching K+ Invest Flutter app (lib/api/mock_api.dart).
ASSET_CATALOG: Dict[str, Dict[str, Any]] = {
    "AAPL": {"name": "Apple Inc.", "market": "US", "currency": "USD", "price": 231.40, "yahoo": "AAPL"},
    "NVDA": {"name": "NVIDIA Corp.", "market": "US", "currency": "USD", "price": 142.85, "yahoo": "NVDA"},
    "TSLA": {"name": "Tesla Inc.", "market": "US", "currency": "USD", "price": 352.10, "yahoo": "TSLA"},
    "MSFT": {"name": "Microsoft Corp.", "market": "US", "currency": "USD", "price": 441.20, "yahoo": "MSFT"},
    "VOO": {"name": "Vanguard S&P 500 ETF", "market": "US", "currency": "USD", "price": 548.30, "yahoo": "VOO"},
    "PTT": {"name": "PTT PCL", "market": "TH", "currency": "THB", "price": 32.75, "yahoo": "PTT.BK"},
    "CPALL": {"name": "CP ALL PCL", "market": "TH", "currency": "THB", "price": 58.50, "yahoo": "CPALL.BK"},
    "KBANK": {"name": "Kasikornbank PCL", "market": "TH", "currency": "THB", "price": 152.00, "yahoo": "KBANK.BK"},
    "AOT": {"name": "Airports of Thailand", "market": "TH", "currency": "THB", "price": 61.25, "yahoo": "AOT.BK"},
    "K-USA-A": {"name": "K US Equity Fund", "market": "FUND", "currency": "THB", "price": 18.4521, "yahoo": None},
    "K-GTECH": {"name": "K Global Tech Fund", "market": "FUND", "currency": "THB", "price": 12.1033, "yahoo": None},
    "K-FIXED": {"name": "K Fixed Income Fund", "market": "FUND", "currency": "THB", "price": 11.0207, "yahoo": None},
    "GOLD": {"name": "Gold 99.99% (per gram)", "market": "GOLD", "currency": "THB", "price": 2985.00, "yahoo": None},
}

# FX sell rates (THB per 1 unit of foreign currency) used for THB valuation.
DEFAULT_FX_SELL_THB: Dict[str, float] = {
    "THB": 1.0,
    "USD": 34.05,
    "JPY": 0.224,
    "EUR": 36.80,
    "GBP": 43.20,
    "SGD": 25.30,
}

MARKET_ALLOCATION_LABEL: Dict[str, str] = {
    "US": "US stocks",
    "TH": "Thai stocks",
    "FUND": "Funds",
    "GOLD": "Gold",
}


class PriceProvider:
    """In-memory TTL-cached market price & FX provider with deterministic fallback."""

    def __init__(self, ttl_seconds: float = 60.0, timeout_seconds: float = 2.0) -> None:
        self.ttl_seconds = ttl_seconds
        self.timeout_seconds = timeout_seconds
        self._cache: Dict[str, Tuple[float, float]] = {}

    def clear_cache(self) -> None:
        self._cache.clear()

    def _live_enabled(self) -> bool:
        return os.getenv("KINVEST_LIVE_PRICES", "false").strip().lower() in ("1", "true", "yes")

    def _fetch_yahoo_price(self, yahoo_symbol: str) -> Optional[float]:
        url = f"https://query1.finance.yahoo.com/v8/finance/chart/{yahoo_symbol}"
        try:
            with httpx.Client(timeout=self.timeout_seconds) as client:
                resp = client.get(
                    url,
                    params={"range": "1d", "interval": "1d"},
                    headers={"User-Agent": "KInvest-Portfolio/1.0"},
                )
                resp.raise_for_status()
                payload = resp.json()
                meta = payload["chart"]["result"][0]["meta"]
                price = float(meta.get("regularMarketPrice") or meta.get("previousClose"))
                if price > 0:
                    return price
        except Exception:
            return None
        return None

    def get_asset_price(self, symbol: str, default_price: float = 1.0) -> float:
        meta = ASSET_CATALOG.get(symbol)
        fallback = float(meta["price"]) if meta else float(default_price)
        cache_key = f"asset:{symbol}"
        now = time.monotonic()
        cached = self._cache.get(cache_key)
        if cached and cached[0] > now:
            return cached[1]

        price = fallback
        if self._live_enabled() and meta and meta.get("yahoo"):
            live = self._fetch_yahoo_price(str(meta["yahoo"]))
            if live is not None:
                price = round(live, 4)

        self._cache[cache_key] = (now + self.ttl_seconds, price)
        return price

    def get_fx_rate_thb(self, currency: str) -> float:
        ccy = currency.upper()
        if ccy == "THB":
            return 1.0
        fallback = DEFAULT_FX_SELL_THB.get(ccy, 1.0)
        cache_key = f"fx:{ccy}THB"
        now = time.monotonic()
        cached = self._cache.get(cache_key)
        if cached and cached[0] > now:
            return cached[1]

        rate = fallback
        if self._live_enabled():
            live = self._fetch_yahoo_price(f"{ccy}THB=X")
            if live is not None:
                # Apply realistic K+ Invest 0.10 THB sell spread from mid rate
                rate = round(max(0.0001, live - 0.10), 4)

        self._cache[cache_key] = (now + self.ttl_seconds, rate)
        return rate


price_provider = PriceProvider()


# ==================== Pydantic Schemas ====================


class HoldingDetail(BaseModel):
    symbol: str
    name: str
    market: MarketType
    currency: str
    qty: float
    cost: float
    price: float
    value_thb: float
    cost_thb: float
    pnl_thb: float
    pnl_pct: float


class PortfolioSummary(BaseModel):
    total_thb: float
    save_thb: float
    fcd_usd: float
    fcd_thb: float
    gold_grams: float
    gold_thb: float
    invested_thb: float
    total_cost_thb: float
    total_pnl_thb: float
    total_pnl_pct: float
    fx_usd_thb: float
    allocation: Dict[str, float]
    allocation_pct: Dict[str, float]
    currency: str = "THB"
    updated_at: str


class OrderOut(BaseModel):
    id: str
    symbol: str
    market: MarketType
    side: Literal["BUY", "SELL"]
    order_type: Literal["MARKET", "LIMIT"]
    qty: float
    price: float
    amount: float
    currency: Literal["USD", "THB"]
    status: str
    created_at: str


class GuruPortfolio(BaseModel):
    id: str
    owner: str
    title: str
    ytd: float
    top: List[str]
    followers: int
    following: bool


class MissionOut(BaseModel):
    id: str
    title: str
    reward: int
    done: bool
    claimed: bool


class MissionsResponse(BaseModel):
    points: int
    missions: List[MissionOut]


class MissionClaimResponse(BaseModel):
    mission: MissionOut
    reward_claimed: int = Field(..., ge=0)
    points: int = Field(..., ge=0)


class AuditLogEntry(BaseModel):
    id: int
    at: str
    service: str
    method: str
    path: str
    status: int
    duration_ms: float


# ==================== Startup Seeding ====================


def seed_portfolio_social_data() -> None:
    """Idempotently seed realistic unified orders and initial audit entries."""
    now = datetime.now(timezone.utc)
    with db_session() as conn:
        order_count = conn.execute(
            "SELECT COUNT(*) AS cnt FROM orders WHERE user_id = ?",
            (DEMO_USER_ID,),
        ).fetchone()["cnt"]
        if order_count == 0:
            orders_seed = [
                (
                    "ord-seed-1",
                    "AAPL",
                    "US",
                    "BUY",
                    "MARKET",
                    2.5,
                    208.00,
                    520.00,
                    "USD",
                    "FILLED",
                    (now - timedelta(days=14)).isoformat(),
                ),
                (
                    "ord-seed-2",
                    "NVDA",
                    "US",
                    "BUY",
                    "MARKET",
                    4.0,
                    120.00,
                    480.00,
                    "USD",
                    "FILLED",
                    (now - timedelta(days=10)).isoformat(),
                ),
                (
                    "ord-seed-3",
                    "PTT",
                    "TH",
                    "BUY",
                    "LIMIT",
                    300.0,
                    33.00,
                    9900.00,
                    "THB",
                    "FILLED",
                    (now - timedelta(days=7)).isoformat(),
                ),
                (
                    "ord-seed-4",
                    "K-USA-A",
                    "FUND",
                    "BUY",
                    "MARKET",
                    820.5,
                    17.0628,
                    14000.00,
                    "THB",
                    "FILLED",
                    (now - timedelta(days=5)).isoformat(),
                ),
                (
                    "ord-seed-5",
                    "GOLD",
                    "GOLD",
                    "BUY",
                    "MARKET",
                    3.25,
                    2985.00,
                    9701.25,
                    "THB",
                    "FILLED",
                    (now - timedelta(days=2)).isoformat(),
                ),
            ]
            conn.executemany(
                """
                INSERT OR IGNORE INTO orders
                (id, user_id, symbol, market, side, order_type, qty, price, amount, currency, status, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (oid, DEMO_USER_ID, sym, mkt, side, otype, qty, price, amt, ccy, st, ts)
                    for oid, sym, mkt, side, otype, qty, price, amt, ccy, st, ts in orders_seed
                ],
            )

        audit_count = conn.execute("SELECT COUNT(*) AS cnt FROM audit_logs").fetchone()["cnt"]
        if audit_count == 0:
            audit_seed = [
                ((now - timedelta(minutes=15)).isoformat(), "auth-kyc", "POST", "/public/auth/demo-login", 200, 12.4),
                ((now - timedelta(minutes=10)).isoformat(), "cash-transfer", "GET", "/secure/save/account", 200, 4.8),
                ((now - timedelta(minutes=5)).isoformat(), "equities-market", "GET", "/public/market/quotes", 200, 18.2),
            ]
            conn.executemany(
                """
                INSERT INTO audit_logs (at, service, method, path, status, duration_ms)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                audit_seed,
            )


# ==================== App Initialization ====================

app = create_app(
    service_name=SERVICE_NAME,
    title=SERVICE_TITLE,
    version="1.0.0",
    port=SERVICE_PORT,
    init_database=True,
)

_base_lifespan = app.router.lifespan_context


@asynccontextmanager
async def _service_lifespan(fastapi_app: FastAPI):
    async with _base_lifespan(fastapi_app):
        seed_portfolio_social_data()
        yield


app.router.lifespan_context = _service_lifespan


# ==================== Helpers ====================


def _build_holding_details(user_id: str, market_filter: Optional[str] = None) -> List[HoldingDetail]:
    with db_session() as conn:
        if market_filter:
            rows = conn.execute(
                """
                SELECT symbol, market, currency, qty, cost
                FROM holdings
                WHERE user_id = ? AND market = ? AND qty > 0
                ORDER BY id ASC
                """,
                (user_id, market_filter),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT symbol, market, currency, qty, cost
                FROM holdings
                WHERE user_id = ? AND qty > 0
                ORDER BY id ASC
                """,
                (user_id,),
            ).fetchall()

    details: List[HoldingDetail] = []
    for row in rows:
        symbol = str(row["symbol"])
        market = str(row["market"])
        currency = str(row["currency"])
        qty = float(row["qty"])
        cost = float(row["cost"])
        meta = ASSET_CATALOG.get(symbol)
        name = str(meta["name"]) if meta else symbol
        avg_cost = cost / qty if qty > 0 else 1.0
        price = price_provider.get_asset_price(symbol, default_price=avg_cost)
        fx_rate = price_provider.get_fx_rate_thb(currency)
        value_thb = round(qty * price * fx_rate, 2)
        cost_thb = round(cost * fx_rate, 2)
        pnl_thb = round(value_thb - cost_thb, 2)
        pnl_pct = round((pnl_thb / cost_thb) * 100.0, 2) if cost_thb > 0 else 0.0

        details.append(
            HoldingDetail(
                symbol=symbol,
                name=name,
                market=market,  # type: ignore[arg-type]
                currency=currency,
                qty=round(qty, 6),
                cost=round(cost, 2),
                price=round(price, 4),
                value_thb=value_thb,
                cost_thb=cost_thb,
                pnl_thb=pnl_thb,
                pnl_pct=pnl_pct,
            )
        )
    return details


def _row_to_guru(row: Any) -> GuruPortfolio:
    try:
        top_picks = json.loads(row["top_picks_json"])
        if not isinstance(top_picks, list):
            top_picks = []
    except Exception:
        top_picks = []
    return GuruPortfolio(
        id=str(row["id"]),
        owner=str(row["owner"]),
        title=str(row["title"]),
        ytd=float(row["ytd"]),
        top=[str(item) for item in top_picks],
        followers=int(row["followers"]),
        following=bool(row["following"]),
    )


def _row_to_mission(row: Any) -> MissionOut:
    return MissionOut(
        id=str(row["id"]),
        title=str(row["title"]),
        reward=int(row["reward"]),
        done=bool(row["done"]),
        claimed=bool(row["claimed"]),
    )


# ==================== Portfolio Endpoints ====================


@app.get("/secure/portfolio/summary", response_model=PortfolioSummary, tags=["portfolio-social"])
def get_portfolio_summary(user: AuthContext = Depends(get_current_user)) -> PortfolioSummary:
    """Consolidated net worth & asset allocation across Cash THB, FCD USD, Gold, US, TH, and Funds."""
    with db_session() as conn:
        wallet_rows = conn.execute(
            """
            SELECT account_type, currency, balance
            FROM wallets
            WHERE user_id = ?
            """,
            (user.user_id,),
        ).fetchall()

    save_thb = 0.0
    fcd_usd = 0.0
    fcd_thb = 0.0
    fx_usd_thb = price_provider.get_fx_rate_thb("USD")

    for w in wallet_rows:
        acct_type = str(w["account_type"]).upper()
        ccy = str(w["currency"]).upper()
        bal = float(w["balance"])
        if acct_type == "SAVE" and ccy == "THB":
            save_thb += bal
        elif acct_type == "FCD":
            if ccy == "USD":
                fcd_usd += bal
            fcd_thb += bal * price_provider.get_fx_rate_thb(ccy)

    save_thb = round(save_thb, 2)
    fcd_usd = round(fcd_usd, 2)
    fcd_thb = round(fcd_thb, 2)

    holdings = _build_holding_details(user.user_id)

    gold_grams = 0.0
    gold_thb = 0.0
    us_thb = 0.0
    th_thb = 0.0
    funds_thb = 0.0
    total_cost_thb = 0.0

    for h in holdings:
        total_cost_thb += h.cost_thb
        if h.market == "GOLD":
            gold_grams += h.qty
            gold_thb += h.value_thb
        elif h.market == "US":
            us_thb += h.value_thb
        elif h.market == "TH":
            th_thb += h.value_thb
        elif h.market == "FUND":
            funds_thb += h.value_thb

    gold_grams = round(gold_grams, 4)
    gold_thb = round(gold_thb, 2)
    us_thb = round(us_thb, 2)
    th_thb = round(th_thb, 2)
    funds_thb = round(funds_thb, 2)
    invested_thb = round(us_thb + th_thb + funds_thb, 2)
    total_cost_thb = round(total_cost_thb, 2)

    holdings_value_thb = round(invested_thb + gold_thb, 2)
    total_pnl_thb = round(holdings_value_thb - total_cost_thb, 2)
    total_pnl_pct = round((total_pnl_thb / total_cost_thb) * 100.0, 2) if total_cost_thb > 0 else 0.0

    total_thb = round(save_thb + fcd_thb + invested_thb + gold_thb, 2)

    allocation = {
        "Cash (THB)": save_thb,
        "Cash (USD)": fcd_thb,
        "Gold": gold_thb,
        "US stocks": us_thb,
        "Thai stocks": th_thb,
        "Funds": funds_thb,
    }
    allocation_pct = {
        label: round((val / total_thb) * 100.0, 2) if total_thb > 0 else 0.0
        for label, val in allocation.items()
    }

    return PortfolioSummary(
        total_thb=total_thb,
        save_thb=save_thb,
        fcd_usd=fcd_usd,
        fcd_thb=fcd_thb,
        gold_grams=gold_grams,
        gold_thb=gold_thb,
        invested_thb=invested_thb,
        total_cost_thb=total_cost_thb,
        total_pnl_thb=total_pnl_thb,
        total_pnl_pct=total_pnl_pct,
        fx_usd_thb=fx_usd_thb,
        allocation=allocation,
        allocation_pct=allocation_pct,
        currency="THB",
        updated_at=utc_now_iso(),
    )


@app.get("/secure/portfolio/holdings", response_model=List[HoldingDetail], tags=["portfolio-social"])
def get_portfolio_holdings(
    market: Optional[MarketType] = Query(default=None, description="Optional market filter"),
    user: AuthContext = Depends(get_current_user),
) -> List[HoldingDetail]:
    """Get all holdings with live valuation and unrealized P&L."""
    return _build_holding_details(user.user_id, market_filter=market)


@app.get("/secure/portfolio/orders", response_model=List[OrderOut], tags=["portfolio-social"])
def get_portfolio_orders(
    market: Optional[MarketType] = Query(default=None, description="Filter by asset class"),
    limit: int = Query(default=50, ge=1, le=200),
    user: AuthContext = Depends(get_current_user),
) -> List[OrderOut]:
    """Get unified order history across all asset classes."""
    with db_session() as conn:
        if market:
            rows = conn.execute(
                """
                SELECT id, symbol, market, side, order_type, qty, price, amount, currency, status, created_at
                FROM orders
                WHERE user_id = ? AND market = ?
                ORDER BY created_at DESC, id DESC
                LIMIT ?
                """,
                (user.user_id, market, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT id, symbol, market, side, order_type, qty, price, amount, currency, status, created_at
                FROM orders
                WHERE user_id = ?
                ORDER BY created_at DESC, id DESC
                LIMIT ?
                """,
                (user.user_id, limit),
            ).fetchall()

    return [
        OrderOut(
            id=str(r["id"]),
            symbol=str(r["symbol"]),
            market=str(r["market"]),  # type: ignore[arg-type]
            side=str(r["side"]),  # type: ignore[arg-type]
            order_type=str(r["order_type"]),  # type: ignore[arg-type]
            qty=float(r["qty"]),
            price=float(r["price"]),
            amount=float(r["amount"]),
            currency=str(r["currency"]),  # type: ignore[arg-type]
            status=str(r["status"]),
            created_at=str(r["created_at"]),
        )
        for r in rows
    ]


# ==================== Social / Guru Portfolio Endpoints ====================


@app.get("/secure/social/gurus", response_model=List[GuruPortfolio], tags=["portfolio-social"])
def list_guru_portfolios(user: AuthContext = Depends(get_current_user)) -> List[GuruPortfolio]:
    """List Guru Portfolios with YTD performance, top picks, and follower counts."""
    _ = user
    with db_session() as conn:
        rows = conn.execute(
            """
            SELECT id, owner, title, ytd, top_picks_json, followers, following
            FROM gurus
            ORDER BY id ASC
            """
        ).fetchall()
    return [_row_to_guru(r) for r in rows]


@app.post(
    "/secure/social/gurus/{guru_id}/follow",
    response_model=GuruPortfolio,
    tags=["portfolio-social"],
)
def toggle_follow_guru(
    guru_id: str,
    user: AuthContext = Depends(get_current_user),
) -> GuruPortfolio:
    """Toggle follow/unfollow on a Guru Portfolio."""
    _ = user
    with db_session() as conn:
        row = conn.execute(
            """
            SELECT id, owner, title, ytd, top_picks_json, followers, following
            FROM gurus
            WHERE id = ?
            """,
            (guru_id,),
        ).fetchone()
        if row is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Guru portfolio '{guru_id}' not found",
            )

        currently_following = bool(row["following"])
        new_following = 0 if currently_following else 1
        delta = -1 if currently_following else 1
        new_followers = max(0, int(row["followers"]) + delta)

        conn.execute(
            "UPDATE gurus SET following = ?, followers = ? WHERE id = ?",
            (new_following, new_followers, guru_id),
        )
        updated = conn.execute(
            """
            SELECT id, owner, title, ytd, top_picks_json, followers, following
            FROM gurus
            WHERE id = ?
            """,
            (guru_id,),
        ).fetchone()

    return _row_to_guru(updated)


# ==================== Missions & K Points Endpoints ====================


@app.get("/secure/missions", response_model=MissionsResponse, tags=["portfolio-social"])
def get_missions(user: AuthContext = Depends(get_current_user)) -> MissionsResponse:
    """Get K Points balance and missions list."""
    with db_session() as conn:
        user_row = conn.execute(
            "SELECT points FROM users WHERE id = ?",
            (user.user_id,),
        ).fetchone()
        points = int(user_row["points"]) if user_row is not None else 0

        mission_rows = conn.execute(
            """
            SELECT id, title, reward, done, claimed
            FROM missions
            WHERE user_id = ?
            ORDER BY id ASC
            """,
            (user.user_id,),
        ).fetchall()

    return MissionsResponse(
        points=points,
        missions=[_row_to_mission(r) for r in mission_rows],
    )


@app.post(
    "/secure/missions/{mission_id}/complete",
    response_model=MissionOut,
    tags=["portfolio-social"],
)
def complete_mission(
    mission_id: str,
    user: AuthContext = Depends(get_current_user),
) -> MissionOut:
    """Mark a mission as completed."""
    with db_session() as conn:
        row = conn.execute(
            """
            SELECT id, title, reward, done, claimed
            FROM missions
            WHERE id = ? AND user_id = ?
            """,
            (mission_id, user.user_id),
        ).fetchone()
        if row is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Mission '{mission_id}' not found",
            )

        if not bool(row["done"]):
            conn.execute(
                "UPDATE missions SET done = 1 WHERE id = ? AND user_id = ?",
                (mission_id, user.user_id),
            )
            row = conn.execute(
                """
                SELECT id, title, reward, done, claimed
                FROM missions
                WHERE id = ? AND user_id = ?
                """,
                (mission_id, user.user_id),
            ).fetchone()

    return _row_to_mission(row)


@app.post(
    "/secure/missions/{mission_id}/claim",
    response_model=MissionClaimResponse,
    tags=["portfolio-social"],
)
def claim_mission(
    mission_id: str,
    user: AuthContext = Depends(get_current_user),
) -> MissionClaimResponse:
    """Claim K Points reward for a completed mission."""
    with db_session() as conn:
        row = conn.execute(
            """
            SELECT id, title, reward, done, claimed
            FROM missions
            WHERE id = ? AND user_id = ?
            """,
            (mission_id, user.user_id),
        ).fetchone()
        if row is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Mission '{mission_id}' not found",
            )
        if not bool(row["done"]):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Mission not completed yet",
            )
        if bool(row["claimed"]):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Mission reward already claimed",
            )

        reward = int(row["reward"])
        conn.execute(
            "UPDATE missions SET claimed = 1 WHERE id = ? AND user_id = ?",
            (mission_id, user.user_id),
        )
        conn.execute(
            "UPDATE users SET points = points + ? WHERE id = ?",
            (reward, user.user_id),
        )

        updated_mission = conn.execute(
            """
            SELECT id, title, reward, done, claimed
            FROM missions
            WHERE id = ? AND user_id = ?
            """,
            (mission_id, user.user_id),
        ).fetchone()
        user_row = conn.execute(
            "SELECT points FROM users WHERE id = ?",
            (user.user_id,),
        ).fetchone()
        new_points = int(user_row["points"]) if user_row is not None else reward

    return MissionClaimResponse(
        mission=_row_to_mission(updated_mission),
        reward_claimed=reward,
        points=new_points,
    )


# ==================== API Audit Log Endpoints ====================


@app.get("/secure/audit/logs", response_model=List[AuditLogEntry], tags=["portfolio-social"])
def get_audit_logs(
    limit: int = Query(default=50, ge=1, le=200),
    service: Optional[str] = Query(default=None, description="Optional filter by service name"),
    user: AuthContext = Depends(get_current_user),
) -> List[AuditLogEntry]:
    """Get recent API call audit log entries across services."""
    _ = user
    with db_session() as conn:
        if service:
            rows = conn.execute(
                """
                SELECT id, at, service, method, path, status, duration_ms
                FROM audit_logs
                WHERE service = ?
                ORDER BY id DESC
                LIMIT ?
                """,
                (service, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT id, at, service, method, path, status, duration_ms
                FROM audit_logs
                ORDER BY id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()

    return [
        AuditLogEntry(
            id=int(r["id"]),
            at=str(r["at"]),
            service=str(r["service"]),
            method=str(r["method"]),
            path=str(r["path"]),
            status=int(r["status"]),
            duration_ms=float(r["duration_ms"]),
        )
        for r in rows
    ]


if __name__ == "__main__":
    import uvicorn

    init_db()
    seed_portfolio_social_data()
    uvicorn.run(app, host="0.0.0.0", port=SERVICE_PORT)
