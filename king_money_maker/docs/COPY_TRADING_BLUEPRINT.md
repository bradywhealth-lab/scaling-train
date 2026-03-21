# Copy-Trading Blueprint (Polymarket + Kalshi + Mobile)

This is the concrete playbook for building a serious copy-trading system.

## Hard truth first

- There is no honest way to promise a permanent **80%+ win rate** without defining:
  - timeframe
  - number of trades
  - market categories
  - slippage/fees/latency
- What you can do is build a process that **finds, validates, and continuously re-validates** high-skill wallets.

## What to optimize for

1. **Edge quality** (realized expectancy and ROI, not screenshots)
2. **Sample size** (avoid tiny-sample fraud)
3. **Position sizing discipline** (fractional Kelly + hard caps)
4. **Execution speed** (copy latency + slippage controls)

---

## Data model you need

Per closed trade (leader wallet):

```json
{
  "wallet": "0xabc...",
  "market_id": "12345",
  "category": "weather",
  "side": "YES",
  "entry_notional_usd": 8.5,
  "pnl_usd": 2.2,
  "won": true,
  "opened_at_ts": 1710000000,
  "closed_at_ts": 1710086400
}
```

Without this, you cannot prove skill.

---

## Core equations

### 1) Win rate

\[
\text{WinRate} = \frac{\text{# winning trades}}{\text{# total trades}}
\]

### 2) ROI

\[
\text{ROI} = \frac{\sum \text{PnL}}{\sum \text{Notional}}
\]

### 3) Expectancy

\[
\text{Expectancy} = \mathbb{E}[\text{PnL per trade}]
\]

### 4) Risk-adjusted return (Sharpe-like on per-trade returns)

\[
r_i = \frac{\text{PnL}_i}{\text{Notional}_i}, \quad
\text{SharpeLike} = \frac{\mu(r)}{\sigma(r)}
\]

### 5) Max drawdown (realized equity curve)

\[
\text{MDD} = \max_t(\text{peak}_t - \text{equity}_t)
\]

### 6) Confidence weighting (sample-size penalty)

\[
\text{Confidence} = \min\left(1, \frac{N}{N_{\min}}\right)
\]

### 7) Composite score (example)

\[
\text{Score} = (\alpha W + \beta ROI + \gamma W_{weather} + \delta S - \lambda DD)\cdot C
\]

Where \(W\)=win rate, \(S\)=Sharpe-like, \(DD\)=drawdown ratio, \(C\)=confidence.

---

## Candidate filter for your goal (small-contract winners)

- `min_trades >= 30` (better: 50+)
- `win_rate >= 0.80`
- `avg_notional <= $15` (or p90 notional <= $20)
- if weather-focused: `weather_win_rate >= 0.70` and `weather_trades >= 15`

This is exactly what `scripts/rank_wallets_and_copytrade.py` now supports.

---

## Copy execution policy (do not skip)

For each copied fill:

1. **Trigger range**: copy only if leader notional in `[min_trigger, max_trigger]`
2. **Price guard**: do not copy if market moved more than `max_slippage_bps`
3. **Staleness guard**: ignore fills older than `max_signal_age_ms`
4. **Category whitelist**: weather/news/politics (your choice)
5. **Max concurrent exposure** per market and per category

Sizing:

\[
\text{copy\_notional} = \min(\text{leader\_notional}\cdot k,\ \text{kelly\_cap},\ \text{hard\_max})
\]

where \(k\in(0,1]\) is your follower scaling.

---

## Mobile bot architecture (production path)

### Backend (required)

- **Ingestion service**
  - Pulls leader fills and market snapshots
  - Supports Polymarket and Kalshi adapters
- **Scoring service**
  - Computes wallet metrics nightly and intraday
- **Execution service**
  - Applies risk policy and sends orders
- **State store**
  - Postgres for trades/wallet metrics/order audit
  - Redis for low-latency signals/locks
- **Observability**
  - Structured logs + alerts (order failures, drift, risk limits)

### Mobile app

- React Native or Flutter
- Features:
  - wallet leaderboard + filters
  - "copy profile" setup (sizing mode, trigger range, categories)
  - live feed of copied trades and PnL
  - push alerts for fills/errors

### API contract examples

- `GET /wallets/rankings?category=weather&minWinRate=0.8`
- `POST /copy-profiles`
- `POST /signals/ingest`
- `POST /orders/execute`

---

## Kreo / Openclaw integration strategy

1. Start with webhook execution (already scaffolded in `src/copy_trading/provider_adapters.py`)
2. Replace with official API client once auth/scopes are confirmed
3. Keep provider interface stable so changing vendor does not affect strategy layer

Environment variables:

- `KREO_WEBHOOK_URL`
- `OPENCLAW_WEBHOOK_URL`
- `COPYTRADING_WEBHOOK_URL`

---

## "Buy before the public" interpreted safely

What is realistic and compliant:

- Minimize data and execution latency
- Trade only on received, legitimate signals
- Avoid hidden/private information and market-manipulation behavior

You win with better infra and risk discipline, not illegal information asymmetry.

---

## Immediate next implementation steps

1. Build real trade-history ingestion (Polymarket/Kalshi sources)
2. Backtest ranking thresholds across rolling windows
3. Run in paper mode for 2+ independent market regimes
4. Promote to low-capital live mode with strict kill switches

