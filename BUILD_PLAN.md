# 👑 King Money Maker v2 — Build Plan

## Overview
Complete rewrite of the Polymarket trading bot. Two modes:
1. **Autonomous Mode** — Scans markets, finds +EV opportunities using real data sources, trades automatically
2. **Copy Trading Mode** — Monitors sharp wallets on Polymarket, mirrors their trades with configurable sizing

Both share the same core: API client, risk management, Kelly sizing, logging, and a single `.env` config.

## Architecture

```
king_money_maker_v2/
├── .env.example                    # Single config — paste wallet info, set mode, go
├── .env                            # User's actual config (gitignored)
├── .gitignore
├── README.md                       # Clear setup + usage guide
├── requirements.txt
├── pyproject.toml                  # Modern Python packaging
│
├── config/
│   ├── __init__.py
│   ├── settings.py                 # All settings from .env, validated with pydantic
│   └── constants.py                # API URLs, chain IDs, static values
│
├── core/
│   ├── __init__.py
│   ├── client.py                   # Polymarket CLOB client wrapper
│   ├── gamma.py                    # Gamma API (public market data) — no auth needed
│   ├── orderbook.py                # Order book analysis (best bid/ask, spread, depth)
│   ├── executor.py                 # Trade execution with retry, slippage protection
│   ├── risk.py                     # Risk manager: position limits, daily loss, exposure tracking
│   ├── portfolio.py                # Track open positions, P&L, balance
│   └── models.py                   # Pydantic models: Market, Trade, Position, Signal
│
├── strategies/
│   ├── __init__.py
│   ├── base.py                     # Abstract base strategy
│   ├── arbitrage.py                # Cross-outcome arbitrage (YES+NO < $1)
│   ├── weather.py                  # NOAA-powered weather market strategy
│   ├── ev_scanner.py               # Generic EV scanner with pluggable probability sources
│   └── mean_reversion.py           # Price mean-reversion on high-volume markets
│
├── signals/
│   ├── __init__.py
│   ├── noaa.py                     # NOAA weather forecasts → probability estimates
│   ├── news.py                     # News sentiment via free APIs
│   └── odds.py                     # Cross-reference external odds sources
│
├── copy_trading/
│   ├── __init__.py
│   ├── monitor.py                  # WebSocket + polling wallet monitor
│   ├── tracker.py                  # Track wallet activity history + stats
│   ├── copier.py                   # Mirror trades with sizing modes (fixed/exact/pct/portfolio)
│   └── wallets.py                  # Wallet list management, performance scoring
│
├── utils/
│   ├── __init__.py
│   ├── kelly.py                    # Kelly criterion (full, half, quarter)
│   ├── math_helpers.py             # EV, implied prob, ROI, LMSR
│   ├── logger.py                   # Structured logging (console + file + optional Telegram)
│   └── notifications.py            # Optional Telegram/Discord alerts
│
├── scripts/
│   ├── run_autonomous.py           # Entry point: autonomous trading mode
│   ├── run_copy_trader.py          # Entry point: copy trading mode
│   ├── scan_markets.py             # Read-only market scanner (safe, no trades)
│   ├── scan_wallets.py             # Analyze wallet performance before copying
│   └── backtest.py                 # Simple backtester for strategy validation
│
└── tests/
    ├── test_math.py
    ├── test_risk.py
    ├── test_models.py
    ├── test_kelly.py
    └── test_arbitrage.py
```

## .env.example (What BDUBB pastes his keys into)

```env
# ═══════════════════════════════════════════════
# 👑 KING MONEY MAKER v2 — Configuration
# ═══════════════════════════════════════════════
# Copy this to .env and fill in your values.
# That's it. You're ready to print.

# --- MODE ---
# "autonomous" = bot finds its own trades
# "copy" = mirrors sharp wallets
# "both" = runs both simultaneously
MODE=autonomous

# --- POLYMARKET WALLET ---
POLYMARKET_PRIVATE_KEY=
POLYMARKET_API_KEY=
POLYMARKET_SECRET=
POLYMARKET_PASSPHRASE=
# Leave API_KEY/SECRET/PASSPHRASE blank — bot auto-generates from private key

# --- RISK MANAGEMENT ---
BANKROLL=100.00
MAX_BET_SIZE=10.00
MAX_DAILY_LOSS=25.00
MAX_POSITIONS=10
KELLY_FRACTION=0.25
MIN_EDGE=0.05

# --- AUTONOMOUS SETTINGS ---
SCAN_INTERVAL=60
STRATEGIES=arbitrage,weather,ev_scanner

# --- COPY TRADING SETTINGS ---
# Comma-separated wallet addresses to copy
COPY_WALLETS=
COPY_SIZING=fixed
COPY_AMOUNT=5.00
COPY_FOLLOW_BUYS=true
COPY_FOLLOW_SELLS=true
COPY_MAX_PER_MARKET=25.00

# --- DRY RUN (Paper Trading) ---
DRY_RUN=true

# --- NOTIFICATIONS (Optional) ---
TELEGRAM_BOT_TOKEN=
TELEGRAM_CHAT_ID=

# --- LOGGING ---
LOG_LEVEL=INFO
```

## Key Design Decisions

1. **Pydantic for everything** — validated configs, validated models, no silent failures
2. **Gamma API for reads, CLOB for trades** — Gamma is free/no-auth for market data
3. **Risk manager is SEPARATE from executor** — risk checks happen before any trade touches the API
4. **Copy trader uses Gamma events API** — polls recent activity for target wallets
5. **Quarter-Kelly default** — conservative sizing, can be adjusted
6. **DRY_RUN=true by default** — must explicitly opt into live trading
7. **All strategies are pluggable** — add new ones by extending BaseStrategy
8. **Single .env** — paste keys, pick mode, run. That's it.

## Probability Sources (What Makes Us Actually Profitable)

### Weather (NOAA) — HIGH CONFIDENCE
- NOAA 24-48h forecasts are 93%+ accurate
- Parse market questions for location + date + condition
- Map NOAA probability directly to market price
- Edge: casual bettors use Weather Channel, we use the source data

### Arbitrage — GUARANTEED PROFIT
- Scan for YES+NO < $1.00 across all markets
- Must account for gas fees (~$0.001 on Polygon)
- Race condition: these get snapped fast, we need speed

### Mean Reversion — MODERATE CONFIDENCE
- High-volume markets tend to revert after sharp moves
- Track 24h price changes, flag overreactions
- Use volume-weighted analysis for entry points

### Copy Trading — ASYMMETRIC EDGE
- Find wallets with proven track records
- Mirror their positions with our sizing
- The edge: they did the research, we ride the wave

## Build Order (Priority)

1. Core infrastructure (client, models, config, risk)
2. Gamma API market data fetching
3. Autonomous strategies (arbitrage → weather → EV)
4. Trade executor with dry-run
5. Copy trading monitor + copier
6. Scripts (entry points)
7. Tests
8. README with clear setup instructions

## Success Criteria
- `cp .env.example .env` → paste keys → `python scripts/run_autonomous.py` → prints money
- `python scripts/run_copy_trader.py` → follows sharp wallets → prints money
- `python scripts/scan_markets.py` → see opportunities without risking anything
- All math is tested. All configs are validated. All trades are logged.
