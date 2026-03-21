"""
kelly.py - Kelly Criterion bet sizing.

THE BIG IDEA:
Kelly Criterion tells you HOW MUCH to bet, not WHAT to bet on.
Bet too small = leave money on the table.
Bet too big = risk going broke on a bad streak.
Kelly = the mathematically optimal middle ground.

THE FORMULA:
  f* = (p * b - q) / b

  where:
    f* = fraction of your bankroll to bet
    p  = your estimated probability of winning
    q  = probability of losing (1 - p)
    b  = the odds you're getting (profit / risk)

IMPORTANT: We use QUARTER KELLY (divide by 4) because:
  1. You're probably overestimating your edge
  2. It smooths out the losing streaks
  3. Professional traders all do this
"""


def kelly_bet_size(
    estimated_probability: float,
    market_price: float,
    bankroll: float,
    kelly_fraction: float = 0.25,
) -> dict:
    """
    Calculate how much to bet using Kelly Criterion.
    
    Args:
        estimated_probability: YOUR estimate that the event happens (0.0 to 1.0)
        market_price: Current market price for YES shares (0.0 to 1.0)
        bankroll: Your total available capital in USDC
        kelly_fraction: Safety multiplier (0.25 = quarter Kelly, recommended)
    
    Returns:
        dict with:
            - bet_size: dollar amount to wager
            - fraction: what % of bankroll
            - edge: your estimated advantage
            - should_bet: True if there's a positive edge
    
    Example:
        >>> kelly_bet_size(0.70, 0.50, 1000.0, 0.25)
        {'bet_size': 100.0, 'fraction': 0.10, 'edge': 0.20, 'should_bet': True}
    """
    # Input validation
    if not (0 < estimated_probability < 1):
        return {"bet_size": 0, "fraction": 0, "edge": 0, "should_bet": False}
    if not (0 < market_price < 1):
        return {"bet_size": 0, "fraction": 0, "edge": 0, "should_bet": False}
    if bankroll <= 0:
        return {"bet_size": 0, "fraction": 0, "edge": 0, "should_bet": False}

    p = estimated_probability       # Chance of winning
    q = 1.0 - p                     # Chance of losing
    b = (1.0 - market_price) / market_price  # Odds: profit / risk
    
    # Kelly formula: f* = (p * b - q) / b
    # Simplified for binary markets: f* = (p - market_price) / (1 - market_price)
    if (1.0 - market_price) == 0:
        return {"bet_size": 0, "fraction": 0, "edge": 0, "should_bet": False}
    
    full_kelly = (p - market_price) / (1.0 - market_price)
    edge = p - market_price  # Your advantage over the market
    
    # No edge = no bet
    if full_kelly <= 0 or edge <= 0:
        return {"bet_size": 0, "fraction": 0, "edge": edge, "should_bet": False}
    
    # Apply fractional Kelly for safety
    adjusted_fraction = full_kelly * kelly_fraction
    bet_size = bankroll * adjusted_fraction
    
    return {
        "bet_size": round(bet_size, 2),
        "fraction": round(adjusted_fraction, 4),
        "edge": round(edge, 4),
        "full_kelly_fraction": round(full_kelly, 4),
        "should_bet": True,
    }
