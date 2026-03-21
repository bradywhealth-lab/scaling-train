"""
Market filtering rules.
Controls WHICH markets the bot looks at.
"""

# Only look at markets with at least this much liquidity (in USDC)
# Low liquidity = hard to get in/out of trades
MIN_LIQUIDITY = 1000.0

# Only look at markets that resolve within this many days
# Shorter = faster compounding, less capital lockup
MAX_DAYS_TO_RESOLUTION = 30

# Skip markets with prices very close to 0 or 1
# (Not enough room for profit)
MIN_PRICE = 0.05
MAX_PRICE = 0.95

# Market categories to scan (empty = scan all)
# Options: "politics", "crypto", "sports", "science", "weather", "entertainment"
ALLOWED_CATEGORIES = []

# Market categories to NEVER trade
BLOCKED_CATEGORIES = []

# Keywords to look for in market titles (empty = no filter)
KEYWORD_FILTER = []
