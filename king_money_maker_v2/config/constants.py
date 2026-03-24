"""
Constants for King Money Maker v2.

Static values, API endpoints, and Polymarket contract addresses.
"""

from decimal import Decimal

# ============= Blockchain =============
POLYGON_CHAIN_ID = 137
POLYMERCHANT_CONTRACT = "0x4bFb41dcd8DAF0452F584ca0630CFbD14F4124a0"
USDC_CONTRACT = "0x2791Bca1f2de4661ED88A30C99A7a9449Aa84174"

# ============= API Endpoints =============
CLOB_API_URL = "https://clob.polymarket.com"
GAMMA_API_URL = "https://gamma-api.polymarket.com"
WS_URL = "wss://ws-subscriptions-clob.polymarket.com"

# ============= CLOB Constants =============
PLACEHOLDER_CLOB_PER_PROMISE = "1000000000000000"
TOKEN_SCALE = 10**18

# ============= Trading Sides =============
SIDE_BUY = "BUY"
SIDE_SELL = "SELL"

# ============= Order Types =============
ORDER_TYPE_LIMIT = "LIMIT"
ORDER_TYPE_MARKET = "MARKET"

# ============= Market Status =============
MARKET_STATUS_OPEN = "open"
MARKET_STATUS_CLOSED = "closed"
MARKET_STATUS_SETTLED = "settled"

# ============= Outcome Types =============
OUTCOME_YES = "Yes"
OUTCOME_NO = "No"

# ============= Risk Constants =============
DEFAULT_MAX_POSITIONS = 10
DEFAULT_MAX_DAILY_LOSS_RATIO = Decimal("0.25")  # 25% of bankroll
DEFAULT_KELLY_FRACTION = Decimal("0.25")  # Quarter-Kelly
DEFAULT_MIN_EDGE = Decimal("0.05")  # 5% edge minimum

# ============= Trading Constants =============
MIN_PRICE = Decimal("0.01")
MAX_PRICE = Decimal("0.99")
DEFAULT_SLIPPAGE_TOLERANCE = Decimal("0.02")  # 2%

# ============= Copy Trading =============
COPY_SIZING_FIXED = "fixed"
COPY_SIZING_EXACT = "exact"
COPY_SIZING_PERCENT = "percent"
COPY_SIZING_PORTFOLIO = "portfolio"
COPY_SIZING_KELLY = "kelly"

# ============= Strategy Names =============
STRATEGY_ARBITRAGE = "arbitrage"
STRATEGY_WEATHER = "weather"
STRATEGY_TEMPERATURE_LADDER = "temperature_ladder"
STRATEGY_EV_SCANNER = "ev_scanner"
STRATEGY_MEAN_REVERSION = "mean_reversion"

# ============= Logging =============
LOG_FORMAT = "<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level: <8}</level> | <cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> - <level>{message}</level>"
