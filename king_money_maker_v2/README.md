# 👑 King Money Maker v2

**Automated Polymarket trading bot with autonomous and copy trading modes.**

King Money Maker v2 is a complete rewrite of the Polymarket trading bot, featuring two powerful modes:

1. **Autonomous Mode** - Scans markets, finds +EV opportunities using real data sources, trades automatically
2. **Copy Trading Mode** - Monitors sharp wallets on Polymarket and mirrors their trades with configurable sizing

Both modes share enterprise-grade core: API client, risk management, Kelly sizing, logging, and a single `.env` config.

## ⚡ Quick Start

```bash
# Clone and navigate
cd king_money_maker_v2

# Install dependencies
pip install -r requirements.txt

# Copy environment template
cp .env.example .env

# Edit .env with your Polymarket wallet private key
# Paste your private key, set DRY_RUN=true for testing

# Run in safe paper trading mode
python scripts/run_autonomous.py

# Or scan markets without trading
python scripts/scan_markets.py
```

## 📋 Features

### Autonomous Mode
- **Arbitrage Scanner** - Finds YES+NO < $1.00 guaranteed profit opportunities
- **Weather Strategy** - NOAA-powered forecasts (93%+ accurate for 24-48h)
- **EV Scanner** - Generic expected value scanner with multiple probability sources
- **Mean Reversion** - Capitalizes on overreactions in high-volume markets
- **Kelly Criterion** - Optimal position sizing (full/half/quarter modes)
- **Risk Management** - Position limits, daily loss limits, exposure controls

### Copy Trading Mode
- **Wallet Monitoring** - Polls Gamma API for target wallet activity
- **Multiple Sizing Modes**:
  - `fixed` - Always same size
  - `exact` - Mirror exact trade size
  - `percent` - Percentage of original trade
  - `portfolio` - Portfolio-based sizing
  - `kelly` - Kelly criterion sizing
- **Performance Tracking** - Tracks wallet stats, win rates, profitability
- **Configurable Following** - Follow buys, sells, or both

### Core Infrastructure
- **Pydantic v2** - Validated configs and models
- **Gamma API Integration** - Free market data, no auth needed
- **CLOB Client** - py-clob-client wrapper for trading
- **Risk Manager** - Separate from executor, checks before any trade
- **Portfolio Tracker** - Positions, P&L, balance
- **Structured Logging** - loguru with file + console + optional Telegram
- **Dry Run Mode** - Paper trading enabled by default

## 📁 Project Structure

```
king_money_maker_v2/
├── .env.example              # Configuration template
├── .env                      # Your actual config (gitignored)
├── requirements.txt          # Python dependencies
├── README.md                 # This file
│
├── config/                   # Configuration management
│   ├── settings.py           # Pydantic settings from .env
│   └── constants.py          # API URLs, constants
│
├── core/                     # Core trading infrastructure
│   ├── models.py             # Pydantic models (Market, Trade, Signal, etc.)
│   ├── client.py             # Polymarket CLOB client wrapper
│   ├── gamma.py              # Gamma API client (market data)
│   ├── orderbook.py          # Order book analysis
│   ├── executor.py           # Trade execution with retry logic
│   ├── risk.py               # Risk manager (limits, exposure)
│   └── portfolio.py          # Portfolio tracking
│
├── strategies/               # Trading strategies
│   ├── base.py               # Abstract base strategy
│   ├── arbitrage.py          # Cross-outcome arbitrage
│   ├── weather.py            # NOAA weather strategy
│   ├── ev_scanner.py         # Generic EV scanner
│   └── mean_reversion.py     # Mean reversion strategy
│
├── signals/                  # Probability sources
│   ├── noaa.py               # NOAA weather API
│   ├── news.py               # News sentiment
│   └── odds.py               # External odds comparison
│
├── copy_trading/             # Copy trading components
│   ├── monitor.py            # Wallet monitoring
│   ├── tracker.py            # Wallet performance tracking
│   ├── copier.py             # Trade copying with sizing modes
│   └── wallets.py            # Wallet list management
│
├── utils/                    # Utilities
│   ├── kelly.py              # Kelly criterion calculations
│   ├── math_helpers.py       # EV, implied prob, ROI
│   ├── logger.py             # Structured logging
│   └── notifications.py      # Telegram/Discord alerts
│
├── scripts/                  # Entry points
│   ├── run_autonomous.py     # Autonomous trading mode
│   ├── run_copy_trader.py    # Copy trading mode
│   ├── scan_markets.py       # Read-only market scanner
│   ├── scan_wallets.py       # Analyze wallet performance
│   └── backtest.py           # Strategy backtesting
│
└── tests/                    # Test suite
    ├── test_math.py
    ├── test_risk.py
    ├── test_models.py
    ├── test_kelly.py
    └── test_arbitrage.py
```

## ⚙️ Configuration

Edit `.env` file with your settings:

```bash
# ═══════════════════════════════════════════════════════════
# 👑 KING MONEY MAKER v2 — Configuration
# ═══════════════════════════════════════════════════════════

# --- MODE ---
MODE=autonomous              # autonomous, copy, or both

# --- POLYMARKET WALLET ---
POLYMARKET_PRIVATE_KEY=       # Your wallet private key (no 0x prefix)
# API credentials auto-generated from private key
POLYMARKET_API_KEY=
POLYMARKET_SECRET=
POLYMARKET_PASSPHRASE=

# --- RISK MANAGEMENT ---
BANKROLL=100.00              # Total trading bankroll in USDC
MAX_BET_SIZE=10.00           # Maximum single bet size
MAX_DAILY_LOSS=25.00         # Maximum daily loss limit
MAX_POSITIONS=10             # Maximum concurrent positions
KELLY_FRACTION=0.25          # Kelly: 1=full, 0.5=half, 0.25=quarter
MIN_EDGE=0.05               # Minimum edge (EV) required (5%)

# --- AUTONOMOUS SETTINGS ---
SCAN_INTERVAL=60             # Market scan interval in seconds
STRATEGIES=arbitrage,weather,ev_scanner  # Comma-separated strategies

# --- COPY TRADING SETTINGS ---
COPY_WALLETS=                # Comma-separated wallet addresses to copy
COPY_SIZING=fixed            # fixed, exact, percent, portfolio, kelly
COPY_AMOUNT=5.00             # Fixed amount for copy trades
COPY_PERCENT=100.00          # Percentage (when sizing=percent)
COPY_FOLLOW_BUYS=true        # Follow buy orders
COPY_FOLLOW_SELLS=true       # Follow sell orders
COPY_MAX_PER_MARKET=25.00    # Maximum position per market

# --- DRY RUN (PAPER TRADING) ---
DRY_RUN=true                 # true = simulate, false = REAL MONEY

# --- NOTIFICATIONS (Optional) ---
TELEGRAM_BOT_TOKEN=
TELEGRAM_CHAT_ID=

# --- LOGGING ---
LOG_LEVEL=INFO
```

## 🚀 Usage

### Autonomous Trading

```bash
python scripts/run_autonomous.py
```

The bot will:
1. Fetch markets from Gamma API
2. Run enabled strategies
3. Generate signals
4. Check risk limits
5. Execute trades (or simulate in dry run)

### Copy Trading

```bash
# 1. Find profitable wallets at polymarket.com/profile/<address>
# 2. Add their addresses to .env: COPY_WALLETS=0x...,0x...
# 3. Run copy trader

python scripts/run_copy_trader.py
```

### Market Scanner (Safe, No Trades)

```bash
python scripts/scan_markets.py
```

Outputs current opportunities without risking any money.

### Wallet Performance Analyzer

```bash
# Add wallets to .env first
python scripts/scan_wallets.py
```

Shows trade count, volume, and activity for target wallets.

### Backtesting

```bash
python scripts/backtest.py --strategy arbitrage --days 7 --bankroll 1000
```

Test strategies against simulated conditions.

## 📊 Strategies Explained

### Arbitrage (Guaranteed Profit)
- Scans for `YES_price + NO_price < $1.00`
- Buys both outcomes for risk-free profit
- Race condition: these disappear quickly
- Minimum 2 cent profit threshold to account for gas

### Weather (High Confidence)
- NOAA 24-48h forecasts are 93%+ accurate
- Parses market questions for location/date
- Compares NOAA probability to market price
- Edge = better data vs casual bettors using Weather Channel

### EV Scanner (Multi-Source)
- Combines multiple probability sources:
  - Market implied probability
  - NOAA forecasts (for weather markets)
  - News sentiment analysis
  - External odds comparison
- Uses weighted average for final estimate
- Trades when edge > threshold

### Mean Reversion (Liquid Markets)
- Targets high-volume markets (>$10k liquidity)
- Identifies order book imbalances
- Bets on price normalization
- Lower confidence, smaller position sizes

## 🎯 Risk Management

All trades pass through the risk manager before execution:

- **Position Size Limits** - Never exceeds `MAX_BET_SIZE`
- **Daily Loss Limit** - Stops trading when `MAX_DAILY_LOSS` reached
- **Max Positions** - Limit concurrent open positions
- **Per-Market Exposure** - Caps total exposure per market
- **Minimum Edge** - Only trades with `EV >= MIN_EDGE`

## 📈 Kelly Criterion

Position sizing uses the Kelly criterion:

```
f* = (p - market_price) / (1 - market_price)
```

Defaults:
- **Quarter-Kelly** (0.25×) - Conservative, recommended
- **Half-Kelly** (0.5×) - Moderate
- **Full-Kelly** (1.0×) - Aggressive, maximum growth

Recommended: Start with quarter-Kelly and increase only if you have proven edge.

## 🧪 Running Tests

```bash
# Install test dependencies
pip install pytest pytest-asyncio pytest-cov

# Run all tests
pytest tests/

# Run with coverage
pytest tests/ --cov=. --cov-report=term-missing

# Run specific test file
pytest tests/test_kelly.py -v
```

## 📝 Development

### Adding a New Strategy

1. Create file in `strategies/your_strategy.py`
2. Inherit from `BaseStrategy`
3. Implement `generate_signals()` method
4. Add to `STRATEGIES` in `.env`

```python
from strategies.base import BaseStrategy, StrategyResult
from core.models import Market

class MyStrategy(BaseStrategy):
    def __init__(self):
        super().__init__("my_strategy")

    async def generate_signals(self, markets: list[Market]) -> StrategyResult:
        result = StrategyResult()
        # Your logic here
        return result
```

### Adding a New Signal Source

1. Create file in `signals/your_source.py`
2. Fetch probability data
3. Return standardized probability estimate
4. Integrate into `EVScannerStrategy`

## ⚠️ Important Warnings

- **Prediction markets are zero-sum before fees**
- **Only ~1.74% of whale accounts are profitable**
- **You can lose your entire bankroll**
- **Past performance ≠ future results**
- **Start with DRY_RUN=true**
- **Never bet more than you can afford to lose**
- **This is software, not financial advice**

## 🔗 Links

- [Polymarket Docs](https://docs.polymarket.com)
- [CLOB API](https://docs.polymarket.com/developers/CLOB/introduction)
- [NOAA Weather API](https://www.weather.gov/documentation/services-web-api)
- [py-clob-client](https://github.com/Polymarket/py-clob-client)

## 📄 License

MIT License - See LICENSE file for details.

## 🤝 Contributing

Contributions welcome! Please:
1. Fork the repository
2. Create a feature branch
3. Make changes with tests
4. Submit a pull request

## ⚡ Disclaimer

This software is provided for educational purposes only. The authors are not responsible for any financial losses incurred through its use. Trading prediction markets involves substantial risk. Only trade with funds you can afford to lose.

---

**Built for the Polymarket community. Trade responsibly.** 🚀
