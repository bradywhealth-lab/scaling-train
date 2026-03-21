# King Money Maker - Polymarket Trading Bot

A math-based automated trading bot for [Polymarket](https://polymarket.com) prediction markets.

## What This Does

This bot connects to Polymarket's API, scans prediction markets for mispriced opportunities,
and places trades when the math says there's an edge. Think of it like a calculator that
finds bets where the odds are in your favor.

## How Polymarket Works (Simple Version)

- **Polymarket** = a website where you bet on real-world outcomes (elections, weather, sports, etc.)
- Every market has **YES** and **NO** shares priced between $0.01 and $1.00
- If you're RIGHT, your share pays **$1.00**. If WRONG, it pays **$0.00**
- YES price + NO price = $1.00 (always)
- **Your edge**: find markets where the price is WRONG compared to the real probability

### Example
A market asks: "Will it rain in NYC tomorrow?" priced at YES = $0.30.
If NOAA weather data says 70% chance of rain, that's a huge mispricing.
You buy YES at $0.30, and if it rains, you get $1.00 back = $0.70 profit per share.

## Project Structure

```
king_money_maker/
├── README.md              ← You are here
├── requirements.txt       ← Python packages to install
├── .env.example           ← Template for your secret keys
├── config/
│   ├── settings.py        ← Bot settings (bet sizes, risk limits)
│   └── markets.py         ← Market filtering rules
├── src/
│   ├── api/
│   │   ├── client.py      ← Connects to Polymarket's API
│   │   ├── markets.py     ← Fetches market data
│   │   └── trading.py     ← Places buy/sell orders
│   ├── strategies/
│   │   ├── base.py        ← Base strategy template
│   │   ├── arbitrage.py   ← Cross-market arbitrage finder
│   │   ├── ev_scanner.py  ← Expected value scanner
│   │   └── weather.py     ← Weather market strategy (NOAA data)
│   ├── utils/
│   │   ├── kelly.py       ← Kelly criterion bet sizing
│   │   ├── math_helpers.py← EV, probability, LMSR calculations
│   │   └── logger.py      ← Logging setup
│   └── models/
│       ├── market.py      ← Market data model
│       └── trade.py       ← Trade data model
├── scripts/
│   ├── scan_markets.py    ← Quick scan for opportunities
│   └── run_bot.py         ← Main bot entry point
├── tests/
│   └── test_math.py       ← Tests for the math functions
├── docs/
│   └── RESEARCH.md        ← Full research report
└── logs/                  ← Bot activity logs
```

## Quick Start

### 1. Install Python Dependencies
```bash
cd ~/Desktop/king_money_maker
pip3 install -r requirements.txt
```

### 2. Set Up Your Environment
```bash
cp .env.example .env
# Edit .env with your Polymarket wallet private key
```

### 3. Scan Markets (Read-Only, No Money Needed)
```bash
python3 scripts/scan_markets.py
```

### 4. Run the Bot (Requires Funded Polymarket Account)
```bash
python3 scripts/run_bot.py
```

### 5. Rank wallets for copy trading (new)
```bash
python3 scripts/rank_wallets_and_copytrade.py --history data/closed_trades.json --top 20
```
See `docs/COPY_TRADING_BLUEPRINT.md` for the full math and mobile architecture.

## Key Math Concepts

### Expected Value (EV)
The average profit/loss per bet if you made it thousands of times:
```
EV = (your_probability × profit_if_right) - ((1 - your_probability) × loss_if_wrong)
```
**Only bet when EV is positive.** That's the entire game.

### Kelly Criterion (How Much to Bet)
```
fraction_of_bankroll = (your_edge) / (odds_against_you)
```
Use QUARTER Kelly (divide by 4) to be safe. Going too big = going broke.

### Arbitrage (Risk-Free Profit)
If YES + NO prices add up to LESS than $1.00, you can buy both and guarantee profit.
Example: YES = $0.45, NO = $0.50 → total $0.95 → buy both → guaranteed $0.05 profit.

## Important Warnings

⚠️ **You CAN lose money.** Only 0.51% of Polymarket wallets profit over $1,000.
⚠️ **Start with paper trading** (scan_markets.py) before risking real money.
⚠️ **Use quarter-Kelly sizing** — never bet more than 5% of your bankroll on one trade.
⚠️ **Polymarket requires USDC on Polygon** — you need crypto to fund your account.
⚠️ **Check your local laws** — prediction market legality varies by jurisdiction.

## Environment Variables

| Variable | Description |
|----------|-------------|
| `POLYMARKET_PRIVATE_KEY` | Your Polygon wallet private key |
| `POLYMARKET_API_KEY` | API key (auto-generated from wallet) |
| `POLYMARKET_SECRET` | API secret (auto-generated) |
| `POLYMARKET_PASSPHRASE` | API passphrase (auto-generated) |
| `MAX_BET_SIZE` | Maximum USDC per single trade |
| `MAX_DAILY_LOSS` | Stop-loss limit per day |
| `DRY_RUN` | Set to "true" for paper trading |
