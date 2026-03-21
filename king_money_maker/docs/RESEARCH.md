# King Money Maker — Research Report

## What is Polymarket?

Polymarket is a prediction market on the Polygon blockchain where you buy/sell
binary outcome shares priced between $0.01 and $1.00. If your outcome happens,
your share pays $1.00. If not, it pays $0.00.

**Key facts:**
- Runs on Polygon (low gas fees, under $0.01)
- Collateral is USDC (a stablecoin pegged to $1 USD)
- Uses a Central Limit Order Book (CLOB) — not an AMM
- Resolution via UMA Optimistic Oracle + Chainlink
- Currently 0% maker and taker fees on most markets

## The Math

### Expected Value (EV)
EV = (your_probability × profit_if_win) - ((1 - your_probability) × loss_if_lose)

Only bet when EV is POSITIVE.

### Kelly Criterion (Bet Sizing)
f* = (P - market_price) / (1 - market_price)

Use quarter-Kelly (divide result by 4) for safety.

### Arbitrage
If YES price + NO price < $1.00, buy both for guaranteed profit.
Example: YES=$0.45 + NO=$0.50 = $0.95 → buy both → profit $0.05

### LMSR (Logarithmic Market Scoring Rule)
C(q) = b * ln(Σ e^(qi/b))
Original prediction market pricing formula. Polymarket now uses CLOB,
but understanding LMSR helps grasp probability ↔ price relationships.

## Proven Strategy Categories

1. **Market Making** — Place orders on both sides, earn the spread
   - Returns: 0.5-2% monthly on $10K+ capital
   - Requires: significant capital, always-on bot

2. **Information Arbitrage** — Use better data than the market
   - Weather: NOAA forecasts (93%+ accuracy for 24-48h)
   - Crypto: on-chain data, exchange feeds
   - Politics: polling aggregators, ground truth sources

3. **Cross-Market Arbitrage** — YES + NO prices summing to < $1.00
   - Risk-free but extremely competitive (bots snap these in seconds)
   - ~46% of multi-outcome markets were mispriced in academic study

4. **Speed Trading** — Race to trade on new information
   - Requires sub-100ms execution, expensive infrastructure

5. **Domain Specialization** — Deep expertise in one category
   - One esports specialist made $3.2M on League of Legends markets
   - Highest win rates come from narrow, deep knowledge

6. **Copy Trading** — Follow top-performing wallets
   - Lower skill required but also lower returns
   - Several open-source tools and paid bots exist

## Polymarket API Architecture

Three services:
- **Gamma API** (gamma-api.polymarket.com) — market data, no auth needed
- **CLOB API** (clob.polymarket.com) — order book + trading, requires API key
- **WebSocket** (ws-subscriptions-clob.polymarket.com) — real-time streaming

Authentication: L1 (wallet signature) → L2 (HMAC API credentials)

Official SDKs:
- Python: py-clob-client (916 GitHub stars)
- TypeScript: @polymarket/clob-client (475 stars)
- Rust: rs-clob-client (616 stars)

Rate limits: ~100 req/min public, 3000/10min for trading endpoints

## Open-Source Bots Worth Studying

- **Polymarket/agents** (1,700 stars) — Official AI agent framework
- **warproxxx/poly-maker** (633 stars) — Market making, $200-800/day documented
- **OctoBot-Prediction-Market** — Copy trading + arbitrage with web UI
- **gengar_polymarket_bot** — Oracle lag exploitation on crypto markets

## The Uncomfortable Reality

- Only **0.51%** of Polymarket wallets have profited over $1,000
- Only **1.74%** of whale accounts (>$50K volume) are profitable
- Prediction markets are ZERO-SUM before fees, NEGATIVE-SUM after
- A Columbia study found 25% average wash trading (fake volume)
- Feb 2026 rule changes killed most taker-side strategies overnight

## Risks

1. **You can lose everything** — binary outcomes snap to $0 or $1
2. **Regulatory uncertainty** — laws vary by jurisdiction
3. **Thin order books** — slippage on larger trades
4. **Oracle risk** — resolution outcomes can be disputed
5. **API changes** — Polymarket can change rules at any time
6. **Bot competition** — you're competing against professional quant firms

## Getting Started Safely

1. Run scan_markets.py to learn what's out there (FREE, no risk)
2. Study the math in utils/kelly.py and utils/math_helpers.py
3. Paper trade with DRY_RUN=true for at least 2 weeks
4. Start with $50-100 if you decide to go live
5. Never bet more than 5% of bankroll on one trade
6. Keep a spreadsheet of every trade to track your REAL edge

## Key Links

- Polymarket docs: https://docs.polymarket.com
- CLOB API: https://docs.polymarket.com/developers/CLOB/introduction
- NOAA weather API: https://www.weather.gov/documentation/services-web-api
- Kelly criterion: https://en.wikipedia.org/wiki/Kelly_criterion
- poly-maker bot: https://github.com/warproxxx/poly-maker
- Official agents: https://github.com/Polymarket/agents
