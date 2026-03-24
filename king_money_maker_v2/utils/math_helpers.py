"""
Mathematical helper functions for trading calculations.

Provides utilities for:
- Expected value (EV) calculations
- Implied probability from prices
- Return on investment (ROI)
- Edge calculations
- Price/probability conversions
"""

from decimal import Decimal
from typing import Optional


def calculate_expected_value(
    probability: Decimal,
    market_price: Decimal,
    stake: Decimal = Decimal("1"),
) -> Decimal:
    """
    Calculate expected value of a bet.

    EV = (P × profit_if_win) - ((1 - P) × stake)
    For prediction markets:
    - BUY: profit_if_win = (1 - market_price) × stake
    - SELL: profit_if_win = market_price × stake

    Args:
        probability: Our estimated probability (0-1).
        market_price: Current market price (0-1).
        stake: Amount staked in USDC.

    Returns:
        Expected value in USDC. Positive = +EV, Negative = -EV.

    Examples:
        >>> calculate_expected_value(Decimal("0.6"), Decimal("0.5"))
        Decimal('0.10')
    """
    if probability > market_price:
        # Buying YES - profit if win is (1 - price)
        profit_if_win = (Decimal("1") - market_price) * stake
        loss_if_lose = market_price * stake
    else:
        # Buying NO - profit if win is price
        profit_if_win = market_price * stake
        loss_if_lose = (Decimal("1") - market_price) * stake

    ev = (probability * profit_if_win) - ((Decimal("1") - probability) * loss_if_lose)

    return ev


def calculate_implied_probability(market_price: Decimal) -> Decimal:
    """
    Calculate implied probability from market price.

    In efficient markets, price ≈ implied probability.
    For binary markets, this is straightforward.

    Args:
        market_price: Market price (0-1).

    Returns:
        Implied probability (0-1).

    Examples:
        >>> calculate_implied_probability(Decimal("0.65"))
        Decimal('0.65')
    """
    return max(Decimal("0.01"), min(Decimal("0.99"), market_price))


def calculate_roi(
    entry_price: Decimal,
    exit_price: Decimal,
    side: str = "BUY",
) -> Decimal:
    """
    Calculate return on investment percentage.

    Args:
        entry_price: Entry price (0-1).
        exit_price: Exit price (0-1).
        side: "BUY" for long, "SELL" for short.

    Returns:
        ROI as a percentage (e.g., 20.0 for 20%).

    Examples:
        >>> calculate_roi(Decimal("0.50"), Decimal("0.60"))
        Decimal('20.00')
    """
    if side.upper() == "BUY":
        profit = exit_price - entry_price
    else:  # SELL
        profit = entry_price - exit_price

    roi = (profit / entry_price) * Decimal("100")

    return roi


def calculate_edge(
    our_probability: Decimal,
    market_price: Decimal,
) -> Decimal:
    """
    Calculate the edge (advantage) over the market.

    Edge = our_probability - market_price

    Args:
        our_probability: Our estimated probability (0-1).
        market_price: Current market price (0-1).

    Returns:
        Edge as decimal (e.g., 0.05 for 5% edge).

    Examples:
        >>> calculate_edge(Decimal("0.60"), Decimal("0.50"))
        Decimal('0.10')
    """
    return our_probability - market_price


def price_to_probability(price: Decimal) -> Decimal:
    """
    Convert a price to a probability.

    In prediction markets, price IS probability (for binary outcomes).

    Args:
        price: Price (0-1).

    Returns:
        Probability (0-1).
    """
    return max(Decimal("0.01"), min(Decimal("0.99"), price))


def probability_to_price(probability: Decimal) -> Decimal:
    """
    Convert a probability to a price.

    Args:
        probability: Probability (0-1).

    Returns:
        Price (0-1).
    """
    return max(Decimal("0.01"), min(Decimal("0.99"), probability))


def calculate_expected_return(
    probability: Decimal,
    odds: Decimal,
) -> Decimal:
    """
    Calculate expected return from probability and decimal odds.

    Args:
        probability: Win probability (0-1).
        odds: Decimal odds (e.g., 2.0 for even money).

    Returns:
        Expected return as decimal.

    Examples:
        >>> calculate_expected_return(Decimal("0.6"), Decimal("2.0"))
        Decimal('1.20')
    """
    return probability * odds


def calculate_break_even_price(stake: Decimal, target_profit: Decimal) -> Decimal:
    """
    Calculate the break-even price for a position.

    Args:
        stake: Amount staked.
        target_profit: Desired profit amount.

    Returns:
        Break-even price (0-1).

    Examples:
        >>> calculate_break_even_price(Decimal("100"), Decimal("20"))
        Decimal('0.20')
    """
    if stake == 0:
        return Decimal("0")

    return target_profit / stake


def calculate_lmsr_cost(
    shares: dict[str, int],
    b: Decimal = Decimal("1.5"),
) -> Decimal:
    """
    Calculate cost using LMSR (Logarithmic Market Scoring Rule).

    C(q) = b × ln(Σ e^(qi/b))

    Note: Polymarket now uses CLOB, not LMSR, but this is useful
    for understanding prediction market pricing.

    Args:
        shares: Dictionary of outcome -> number of shares.
        b: Liquidity parameter (higher = more liquidity).

    Returns:
        Cost in USDC.

    Examples:
        >>> calculate_lmsr_cost({"Yes": 10, "No": 0})
        Decimal('1.50')  # Approximate
    """
    import math

    # Calculate sum of exponentials
    total = Decimal("0")
    for outcome, quantity in shares.items():
        exp_value = Decimal(math.exp(float(quantity) / float(b)))
        total += exp_value

    # Calculate cost
    cost = b * Decimal(math.log(float(total)))

    return cost


def calculate_implied_odds(market_price: Decimal) -> Decimal:
    """
    Calculate decimal odds from market price.

    Decimal odds = 1 / market_price

    Args:
        market_price: Market price (0-1).

    Returns:
        Decimal odds (e.g., 2.0 for 50% probability).

    Examples:
        >>> calculate_implied_odds(Decimal("0.50"))
        Decimal('2.0')
    """
    if market_price == 0:
        return Decimal("0")

    return Decimal("1") / market_price


def calculate_value_probability(
    buy_price: Decimal,
    sell_price: Decimal,
    transaction_cost: Decimal = Decimal("0.001"),
) -> Optional[Decimal]:
    """
    Calculate if there's value in a trade considering transaction costs.

    For a trade to be profitable:
    - Buy: sell_price > buy_price + transaction_cost
    - Sell: buy_price < sell_price - transaction_cost

    Args:
        buy_price: Price to buy at.
        sell_price: Price to sell at.
        transaction_cost: Cost per trade (typically ~$0.001 on Polygon).

    Returns:
        Net profit percentage or None if no value.

    Examples:
        >>> calculate_value_probability(Decimal("0.45"), Decimal("0.56"))
        Decimal('0.109')  # 10.9% profit minus fees
    """
    gross_profit = sell_price - buy_price
    net_profit = gross_profit - (transaction_cost * 2)  # Buy + sell fees

    if net_profit > 0:
        return net_profit

    return None


def calculate_profit_factor(
    wins: list[Decimal],
    losses: list[Decimal],
) -> Decimal:
    """
    Calculate profit factor (total wins / total losses).

    Args:
        wins: List of profit amounts.
        losses: List of loss amounts (positive values).

    Returns:
        Profit factor. > 1 means profitable.

    Examples:
        >>> calculate_profit_factor([Decimal("100"), Decimal("50")], [Decimal("30")])
        Decimal('5.0')
    """
    total_wins = sum(wins)
    total_losses = sum(losses)

    if total_losses == 0:
        return Decimal("999")  # Infinite

    return total_wins / total_losses


def calculate_sharpe_ratio(
    returns: list[Decimal],
    risk_free_rate: Decimal = Decimal("0.0"),
) -> Decimal:
    """
    Calculate Sharpe ratio for a series of returns.

    Args:
        returns: List of returns as decimals (e.g., 0.05 for 5%).
        risk_free_rate: Risk-free rate as decimal.

    Returns:
        Sharpe ratio. Higher is better.

    Examples:
        >>> calculate_sharpe_ratio([Decimal("0.05"), Decimal("0.10"), Decimal("-0.02")])
        Decimal('1.5')  # Approximate
    """
    if not returns:
        return Decimal("0")

    import statistics

    # Calculate average return
    avg_return = sum(returns) / len(returns)

    # Calculate standard deviation
    if len(returns) > 1:
        std_dev = Decimal(statistics.stdev([float(r) for r in returns]))
    else:
        std_dev = Decimal("0")

    if std_dev == 0:
        return Decimal("0")

    # Sharpe = (avg_return - risk_free_rate) / std_dev
    sharpe = (avg_return - risk_free_rate) / std_dev

    return sharpe


def calculate_maximum_drawdown(values: list[Decimal]) -> Decimal:
    """
    Calculate maximum drawdown from a series of portfolio values.

    Args:
        values: List of portfolio values over time.

    Returns:
        Maximum drawdown as a decimal (e.g., 0.15 for 15% drawdown).

    Examples:
        >>> calculate_maximum_drawdown([100, 110, 95, 105])
        Decimal('0.136')  # ~13.6% drawdown from 110 to 95
    """
    if not values:
        return Decimal("0")

    max_value = values[0]
    max_drawdown = Decimal("0")

    for value in values:
        if value > max_value:
            max_value = value

        drawdown = (max_value - value) / max_value if max_value > 0 else Decimal("0")
        max_drawdown = max(max_drawdown, drawdown)

    return max_drawdown


def calculate_win_rate(trades: list[bool]) -> Decimal:
    """
    Calculate win rate from a list of trade results.

    Args:
        trades: List where True = win, False = loss.

    Returns:
        Win rate as decimal (0-1).

    Examples:
        >>> calculate_win_rate([True, False, True, True])
        Decimal('0.75')
    """
    if not trades:
        return Decimal("0")

    wins = sum(1 for t in trades if t)
    return Decimal(wins) / len(trades)
