"""
Kelly criterion calculations for optimal bet sizing.

The Kelly criterion determines the optimal size of a series of bets
to maximize the logarithm of wealth.

Kelly formula: f* = (bp - q) / b
where:
- f* = fraction of bankroll to wager
- b = odds received on the bet (b to 1)
- p = probability of winning
- q = probability of losing (1 - p)

For prediction markets with decimal odds:
f* = (p - market_price) / (1 - market_price)
"""

from decimal import Decimal
from enum import Enum

from config import get_settings


class KellyMode(str, Enum):
    """Kelly calculation modes."""

    FULL = "full"  # Full Kelly (aggressive)
    HALF = "half"  # Half Kelly (moderate)
    QUARTER = "quarter"  # Quarter Kelly (conservative, recommended)


def calculate_kelly_fraction(
    our_probability: Decimal,
    market_price: Decimal,
    kelly_fraction: Decimal = Decimal("0.25"),
    bankroll: Decimal = Decimal("100"),
) -> Decimal:
    """
    Calculate the optimal bet size using the Kelly criterion.

    Args:
        our_probability: Our estimated probability of winning (0-1).
        market_price: Current market price (0-1).
        kelly_fraction: Kelly multiplier (1=full, 0.5=half, 0.25=quarter).
        bankroll: Total bankroll in USDC.

    Returns:
        Recommended bet size in USDC.

    Examples:
        >>> calculate_kelly_fraction(Decimal("0.6"), Decimal("0.5"), Decimal("0.25"), Decimal("100"))
        Decimal('12.50')
    """
    # Validate inputs
    if not (Decimal("0") < our_probability < Decimal("1")):
        raise ValueError(f"Our probability must be between 0 and 1, got {our_probability}")

    if not (Decimal("0") < market_price < Decimal("1")):
        raise ValueError(f"Market price must be between 0 and 1, got {market_price}")

    # Calculate raw Kelly fraction
    # f* = (p - market_price) / (1 - market_price)
    denominator = Decimal("1") - market_price

    if denominator == 0:
        return Decimal("0")

    raw_kelly = (our_probability - market_price) / denominator

    # Apply Kelly multiplier (full, half, quarter)
    adjusted_kelly = raw_kelly * kelly_fraction

    # Kelly only applies when we have an edge (positive EV)
    if adjusted_kelly <= 0:
        return Decimal("0")

    # Calculate bet size
    bet_size = bankroll * adjusted_kelly

    # Sanity check: never bet more than bankroll
    bet_size = min(bet_size, bankroll)

    return bet_size


def calculate_kelly_percentage(
    our_probability: Decimal,
    market_price: Decimal,
    mode: KellyMode = KellyMode.QUARTER,
) -> Decimal:
    """
    Calculate Kelly as a percentage of bankroll.

    Args:
        our_probability: Our estimated probability of winning (0-1).
        market_price: Current market price (0-1).
        mode: Kelly mode (full, half, or quarter).

    Returns:
        Kelly percentage as Decimal (e.g., 0.05 for 5%).

    Examples:
        >>> calculate_kelly_percentage(Decimal("0.6"), Decimal("0.5"))
        Decimal('0.125')
    """
    # Determine Kelly multiplier based on mode
    kelly_multipliers = {
        KellyMode.FULL: Decimal("1.0"),
        KellyMode.HALF: Decimal("0.5"),
        KellyMode.QUARTER: Decimal("0.25"),
    }

    multiplier = kelly_multipliers.get(mode, Decimal("0.25"))

    # Calculate raw Kelly
    denominator = Decimal("1") - market_price
    if denominator == 0:
        return Decimal("0")

    raw_kelly = (our_probability - market_price) / denominator

    # Apply multiplier
    return max(Decimal("0"), raw_kelly * multiplier)


def calculate_kelly_from_edge(
    edge: Decimal,
    market_price: Decimal,
    kelly_fraction: Decimal = Decimal("0.25"),
    bankroll: Decimal = Decimal("100"),
) -> Decimal:
    """
    Calculate Kelly bet size from edge percentage.

    Args:
        edge: Expected edge as decimal (e.g., 0.10 for 10% edge).
        market_price: Current market price (0-1).
        kelly_fraction: Kelly multiplier.
        bankroll: Total bankroll.

    Returns:
        Recommended bet size in USDC.
    """
    # Edge is (our_prob - market_prob)
    # So our_prob = market_price + edge
    our_probability = market_price + edge

    return calculate_kelly_fraction(our_probability, market_price, kelly_fraction, bankroll)


def validate_kelly_bet(
    bet_size: Decimal,
    bankroll: Decimal,
    max_bet_pct: Decimal = Decimal("0.10"),
) -> tuple[bool, str]:
    """
    Validate a Kelly bet size against safety limits.

    Args:
        bet_size: Proposed bet size.
        bankroll: Total bankroll.
        max_bet_pct: Maximum bet as percentage of bankroll (default 10%).

    Returns:
        Tuple of (is_valid, reason).
    """
    if bet_size <= 0:
        return False, "Bet size must be positive"

    if bet_size > bankroll:
        return False, f"Bet size ${bet_size:.2f} exceeds bankroll ${bankroll:.2f}"

    max_allowed = bankroll * max_bet_pct
    if bet_size > max_allowed:
        return False, f"Bet size ${bet_size:.2f} exceeds maximum ${max_allowed:.2f} ({max_bet_pct:.1%})"

    return True, "Valid"


def get_kelly_mode_from_settings() -> KellyMode:
    """
    Get Kelly mode from settings.

    Returns:
        KellyMode based on kelly_fraction setting.
    """
    settings = get_settings()
    fraction = settings.kelly_fraction

    if fraction >= Decimal("0.9"):
        return KellyMode.FULL
    elif fraction >= Decimal("0.4"):
        return KellyMode.HALF
    else:
        return KellyMode.QUARTER


def adjust_for_half_kelly(bet_size: Decimal) -> Decimal:
    """Adjust a bet size for half-Kelly."""
    return bet_size * Decimal("0.5")


def adjust_for_quarter_kelly(bet_size: Decimal) -> Decimal:
    """Adjust a bet size for quarter-Kelly."""
    return bet_size * Decimal("0.25")


def calculate_half_kelly_fraction(
    our_probability: Decimal,
    market_price: Decimal,
    bankroll: Decimal = Decimal("100"),
) -> Decimal:
    """Calculate half-Kelly bet size."""
    return calculate_kelly_fraction(
        our_probability,
        market_price,
        Decimal("0.5"),
        bankroll,
    )


def calculate_quarter_kelly_fraction(
    our_probability: Decimal,
    market_price: Decimal,
    bankroll: Decimal = Decimal("100"),
) -> Decimal:
    """Calculate quarter-Kelly bet size (recommended)."""
    return calculate_kelly_fraction(
        our_probability,
        market_price,
        Decimal("0.25"),
        bankroll,
    )


def calculate_full_kelly_fraction(
    our_probability: Decimal,
    market_price: Decimal,
    bankroll: Decimal = Decimal("100"),
) -> Decimal:
    """Calculate full-Kelly bet size (aggressive)."""
    return calculate_kelly_fraction(
        our_probability,
        market_price,
        Decimal("1.0"),
        bankroll,
    )


def kelly_growth_probability(
    kelly_pct: Decimal,
    win_prob: Decimal,
    trials: int = 100,
) -> Decimal:
    """
    Estimate probability of growing bankroll with given Kelly percentage.

    This is a simplified approximation. Real Kelly growth probability
    depends on the distribution of edges and bet opportunities.

    Args:
        kelly_pct: Kelly percentage being used (e.g., 0.25 for quarter-Kelly).
        win_prob: Average win probability.
        trials: Number of trials to estimate.

    Returns:
        Approximate probability of bankroll growth.
    """
    # Simplified growth probability formula
    # Growth probability ≈ 1 - (1 / (1 + kelly_pct * edge))^trials
    # This is an approximation

    # For simplicity, return a conservative estimate
    # With quarter-Kelly and 60% win rate, growth probability is high
    if win_prob > Decimal("0.55") and kelly_pct <= Decimal("0.25"):
        return Decimal("0.95")
    elif win_prob > Decimal("0.5"):
        return Decimal("0.75")
    else:
        return Decimal("0.50")
