"""
math_helpers.py - Core math functions for prediction market trading.

All the formulas that power the bot's decision-making.
Each function has a plain-English explanation.
"""
import math


def expected_value(estimated_prob: float, market_price: float) -> float:
    """
    Calculate Expected Value (EV) of a YES bet.
    
    EV = how much you'd make ON AVERAGE per $1 bet over many identical bets.
    
    Positive EV = profitable long-term (BET!)
    Negative EV = losing long-term  (SKIP!)
    
    Formula:
        EV = (your_prob × profit_if_win) - ((1 - your_prob) × loss_if_lose)
    
    Example:
        Market price: $0.40 (market says 40% chance)
        Your estimate: 60% chance
        EV = (0.60 × $0.60) - (0.40 × $0.40) = $0.36 - $0.16 = +$0.20
        That's a 20-cent expected profit per share. Great bet!
    
    Args:
        estimated_prob: Your probability estimate (0.0 to 1.0)
        market_price: Current price of YES share (0.0 to 1.0)
    """
    profit_if_win = 1.0 - market_price    # Buy at 0.40, win = $0.60 profit
    loss_if_lose = market_price             # Buy at 0.40, lose = $0.40 lost
    
    ev = (estimated_prob * profit_if_win) - ((1 - estimated_prob) * loss_if_lose)
    return round(ev, 4)


def implied_probability(market_price: float) -> float:
    """
    What probability does the market THINK this event has?
    
    On Polymarket, the price IS the probability.
    YES at $0.65 means the market says 65% chance.
    
    Args:
        market_price: Current YES price (0.0 to 1.0)
    """
    return round(market_price, 4)


def is_arbitrage(yes_price: float, no_price: float) -> dict:
    """
    Check if there's a risk-free arbitrage opportunity.
    
    ARBITRAGE = guaranteed profit regardless of outcome.
    
    HOW IT WORKS:
    YES + NO should always equal $1.00.
    If YES = $0.45 and NO = $0.50, total = $0.95.
    Buy BOTH → pay $0.95 → one of them pays $1.00 → profit = $0.05.
    """
    total_cost = yes_price + no_price
    profit = 1.0 - total_cost  # What you'd pocket guaranteed
    
    return {
        "is_arb": profit > 0.001,  # Need at least 0.1% to cover gas
        "profit_per_pair": round(profit, 4),
        "total_cost": round(total_cost, 4),
        "return_pct": round((profit / total_cost) * 100, 2) if total_cost > 0 else 0,
    }


def lmsr_cost(quantities: list, b: float = 100.0) -> float:
    """
    LMSR (Logarithmic Market Scoring Rule) cost function.
    
    This is the original pricing math prediction markets use.
    Polymarket now uses an order book, but understanding LMSR
    helps you see HOW market prices relate to probabilities.
    
    Formula: C(q) = b * ln(sum(e^(qi/b)))
    
    Args:
        quantities: list of outcome quantities [yes_qty, no_qty]
        b: liquidity parameter (higher = more liquid market)
    """
    exp_sum = sum(math.exp(q / b) for q in quantities)
    return b * math.log(exp_sum)


def lmsr_probability(quantities: list, outcome_index: int, b: float = 100.0) -> float:
    """
    Get the LMSR-implied probability for a specific outcome.
    
    Formula: P(i) = e^(qi/b) / sum(e^(qj/b))
    
    This is the same softmax function used in AI language models!
    """
    exp_values = [math.exp(q / b) for q in quantities]
    total = sum(exp_values)
    return exp_values[outcome_index] / total if total > 0 else 0


def calculate_roi(entry_price: float, exit_price: float) -> float:
    """
    Calculate return on investment for a trade.
    
    Example: Buy at $0.40, sell at $0.70 = 75% ROI
    """
    if entry_price <= 0:
        return 0
    return round((exit_price - entry_price) / entry_price * 100, 2)


def break_even_probability(market_price: float) -> float:
    """
    What probability do you need to JUST break even?
    Answer: the market price itself!
    
    If YES costs $0.60, you need >60% chance to profit long-term.
    """
    return market_price
