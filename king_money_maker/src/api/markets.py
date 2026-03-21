"""
markets.py - Fetches and filters market data from Polymarket.

WHAT THIS DOES:
- Pulls the list of all active prediction markets
- Filters them based on your rules (liquidity, price range, etc.)
- Returns clean data your strategies can use

SIMPLE ANALOGY:
This is like browsing a sports betting site and filtering
for only the games you want to bet on.
"""
import requests
from loguru import logger

# Gamma API = Polymarket's public market data (no auth needed)
GAMMA_URL = "https://gamma-api.polymarket.com"


def fetch_all_markets(limit=100, offset=0):
    """
    Grab all active markets from Polymarket.
    
    Returns a list of market dictionaries, each containing:
    - question: "Will X happen?"
    - tokens: YES and NO token IDs
    - outcomePrices: current prices
    - volume: total USDC traded
    - endDate: when the market resolves
    """
    try:
        response = requests.get(
            f"{GAMMA_URL}/markets",
            params={
                "limit": limit,
                "offset": offset,
                "active": True,
                "closed": False,
            },
            timeout=15,
        )
        response.raise_for_status()
        markets = response.json()
        logger.info(f"Fetched {len(markets)} markets from Polymarket")
        return markets
    except requests.RequestException as e:
        logger.error(f"Failed to fetch markets: {e}")
        return []


def fetch_market_by_id(condition_id: str):
    """Fetch a single market by its condition ID."""
    try:
        response = requests.get(f"{GAMMA_URL}/markets/{condition_id}", timeout=10)
        response.raise_for_status()
        return response.json()
    except requests.RequestException as e:
        logger.error(f"Failed to fetch market {condition_id}: {e}")
        return None


def filter_markets(markets, min_liquidity=1000, min_price=0.05, max_price=0.95):
    """
    Filter markets to only the ones worth looking at.
    
    WHY FILTER?
    - Low liquidity = can't get in/out easily (like a store with no customers)
    - Price near 0 or 1 = market already decided, no edge left
    """
    filtered = []
    for market in markets:
        try:
            # Parse prices from the market data
            prices = market.get("outcomePrices", "")
            if isinstance(prices, str) and prices:
                # Prices come as JSON string like "[0.55, 0.45]"
                import json
                price_list = json.loads(prices)
            elif isinstance(prices, list):
                price_list = prices
            else:
                continue

            yes_price = float(price_list[0]) if price_list else 0
            volume = float(market.get("volume", 0))

            # Apply filters
            if volume < min_liquidity:
                continue
            if yes_price < min_price or yes_price > max_price:
                continue

            filtered.append({
                "question": market.get("question", "Unknown"),
                "condition_id": market.get("conditionId", ""),
                "yes_price": yes_price,
                "no_price": 1.0 - yes_price,
                "volume": volume,
                "end_date": market.get("endDate", ""),
                "tokens": market.get("clobTokenIds", ""),
                "raw": market,  # keep full data if needed
            })
        except (ValueError, IndexError, TypeError) as e:
            logger.debug(f"Skipping malformed market: {e}")
            continue

    logger.info(f"Filtered to {len(filtered)} tradeable markets (from {len(markets)})")
    return filtered


def search_markets(query: str, limit=20):
    """Search markets by keyword (e.g., 'weather', 'bitcoin', 'election')."""
    try:
        response = requests.get(
            f"{GAMMA_URL}/markets",
            params={"tag": query, "limit": limit, "active": True},
            timeout=10,
        )
        response.raise_for_status()
        return response.json()
    except requests.RequestException as e:
        logger.error(f"Search failed: {e}")
        return []
