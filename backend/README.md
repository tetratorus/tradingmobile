# K+ Invest Microservices Backend

Lightweight Python 3.11+ / FastAPI microservices scaffold backing the K+ Invest Flutter app, organized into 8 domain services under `/public`, `/protect`, and `/secure` route groups.

## Domain Services & Ports

| Service ID | Port | Route Prefixes | Scope |
| --- | ---: | --- | --- |
| `auth-kyc` | `8001` | `/public/auth`, `/protect/auth`, `/secure/profile`, `/secure/kyc` | Phone OTP (`0812345678` / `123456`), 6-digit PIN (`123456`), demo login, token issue/revoke, customer profile, KYC/NDID status, TH/EN preferences |
| `cash-transfer` | `8002` | `/secure/save`, `/secure/transfer` | K Save THB account (`125,430.50 THB`, 1.5% p.a.), PromptPay & Thai interbank transfers, deposit/withdraw, paginated transaction history |
| `fx-fcd` | `8003` | `/public/fx`, `/secure/fx`, `/secure/fcd` | Multi-currency FCD wallets (`1,250.00 USD` + JPY/EUR/GBP/SGD), live FX rates (Yahoo Finance + fallback `34.25`), FX buy/sell, quote history, FX ledger |
| `equities-market` | `8004` | `/public/market`, `/secure/stock-order`, `/secure/watchlist` | US fractional stocks & Thai SET stocks (100-share board lots), live quotes & OHLC candles (`1D`–`ALL`), market/limit orders, watchlist, trending, news |
| `funds-dca` | `8005` | `/public/funds`, `/secure/funds`, `/secure/dca` | KAsset mutual funds (NAV, risk 1–8, expense ratio, fact sheets), NAV candles (`1D`–`ALL`), lump-sum buy/redeem, monthly DCA plans |
| `gold` | `8006` | `/public/gold`, `/secure/gold` | Digital Gold 99.99% (`2,985.00 THB/g`, seed `3.25 g`), Yahoo Finance spot conversion + fallback, gold candles (`1D`–`ALL`), buy/sell, MTS/YLG physical redemption |
| `cards` | `8007` | `/secure/card` | K Global Debit Card (`5412 75** **** 4821`), freeze/unfreeze, daily limit (`50,000 THB`), online/overseas/contactless & FCD USD auto-spend toggles, card spend history |
| `portfolio-social` | `8008` | `/secure/portfolio`, `/secure/social`, `/secure/missions`, `/secure/audit` | Consolidated net worth & allocation, holdings & P&L, unified order history, Guru Portfolios, Missions & K Points (`120 pts`), API call audit log |

## Directory Layout

```text
backend/
  openapi/contracts.yaml     # Unified OpenAPI 3.1 contract for all 8 services
  shared/
    db.py                    # Thread-safe SQLite helper + idempotent demo schema/seed
    auth.py                  # Mock JWT / Bearer helper + demo mode dependency
    http_app.py              # FastAPI app factory (CORS, /health, request audit logging)
  services/<id>/             # Independent domain service implementations
  requirements.txt           # fastapi, uvicorn[standard], httpx, pydantic, pytest
```

## Shared Conventions

- **SQLite persistence**: Uses `KINVEST_DB_PATH` if set, else `/data/kinvest.db` when `/data` is writable, else `./data/kinvest.db`. WAL mode is enabled for multi-service concurrency.
- **Auth & demo mode**: Protected endpoints depend on `backend.shared.auth.get_current_user`. Accepts `Bearer <issued-token>`, `Bearer demo-kinvest-token`, or unauthenticated requests by default (`KINVEST_REQUIRE_AUTH=false`).
- **Historical candles**: `GET /public/market/candles/{symbol}`, `GET /public/funds/{symbol}/candles`, and `GET /public/gold/candles` accept `?range=1D|1W|1M|3M|1Y|ALL` and return `[{ts, open, high, low, close}]`.

## Local Setup

```bash
python3 -m pip install -r backend/requirements.txt
python3 -c "import backend.shared"
```
