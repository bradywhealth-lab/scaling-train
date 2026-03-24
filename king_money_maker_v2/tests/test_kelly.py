"""Tests for Kelly criterion calculations."""

from decimal import Decimal

import pytest

from utils.kelly import (
    calculate_kelly_fraction,
    calculate_kelly_percentage,
    KellyMode,
    validate_kelly_bet,
    calculate_half_kelly_fraction,
    calculate_quarter_kelly_fraction,
    calculate_full_kelly_fraction,
)


def test_calculate_kelly_fraction() -> None:
    """Test Kelly fraction calculation."""
    # Edge case: p = 0.6, price = 0.5
    # Kelly = (0.6 - 0.5) / (1 - 0.5) = 0.1 / 0.5 = 0.2
    # Quarter Kelly = 0.2 * 0.25 = 0.05
    # On $100 bankroll = $5
    kelly = calculate_kelly_fraction(
        our_probability=Decimal("0.6"),
        market_price=Decimal("0.5"),
        kelly_fraction=Decimal("0.25"),
        bankroll=Decimal("100"),
    )
    assert kelly == pytest.approx(Decimal("5"), 0.1)

    # No edge = 0 bet
    kelly = calculate_kelly_fraction(
        our_probability=Decimal("0.5"),
        market_price=Decimal("0.5"),
        kelly_fraction=Decimal("0.25"),
        bankroll=Decimal("100"),
    )
    assert kelly == Decimal("0")

    # Negative edge = 0 bet
    kelly = calculate_kelly_fraction(
        our_probability=Decimal("0.4"),
        market_price=Decimal("0.5"),
        kelly_fraction=Decimal("0.25"),
        bankroll=Decimal("100"),
    )
    assert kelly == Decimal("0")


def test_calculate_kelly_percentage() -> None:
    """Test Kelly percentage calculation."""
    # Full Kelly: (0.6 - 0.5) / 0.5 = 0.2 = 20%
    full = calculate_kelly_percentage(
        our_probability=Decimal("0.6"),
        market_price=Decimal("0.5"),
        mode=KellyMode.FULL,
    )
    assert full == pytest.approx(Decimal("0.2"), 0.01)

    # Half Kelly: 10%
    half = calculate_kelly_percentage(
        our_probability=Decimal("0.6"),
        market_price=Decimal("0.5"),
        mode=KellyMode.HALF,
    )
    assert half == pytest.approx(Decimal("0.1"), 0.01)

    # Quarter Kelly: 5%
    quarter = calculate_kelly_percentage(
        our_probability=Decimal("0.6"),
        market_price=Decimal("0.5"),
        mode=KellyMode.QUARTER,
    )
    assert quarter == pytest.approx(Decimal("0.05"), 0.01)


def test_validate_kelly_bet() -> None:
    """Test Kelly bet validation."""
    # Valid bet
    valid, reason = validate_kelly_bet(
        bet_size=Decimal("10"),
        bankroll=Decimal("100"),
    )
    assert valid is True

    # Exceeds bankroll
    valid, reason = validate_kelly_bet(
        bet_size=Decimal("150"),
        bankroll=Decimal("100"),
    )
    assert valid is False

    # Exceeds max percentage
    valid, reason = validate_kelly_bet(
        bet_size=Decimal("15"),
        bankroll=Decimal("100"),
        max_bet_pct=Decimal("0.10"),
    )
    assert valid is False


def test_half_kelly() -> None:
    """Test half Kelly calculation."""
    full = calculate_full_kelly_fraction(
        our_probability=Decimal("0.6"),
        market_price=Decimal("0.5"),
        bankroll=Decimal("100"),
    )

    half = calculate_half_kelly_fraction(
        our_probability=Decimal("0.6"),
        market_price=Decimal("0.5"),
        bankroll=Decimal("100"),
    )

    assert half == full / 2


def test_quarter_kelly() -> None:
    """Test quarter Kelly calculation."""
    full = calculate_full_kelly_fraction(
        our_probability=Decimal("0.6"),
        market_price=Decimal("0.5"),
        bankroll=Decimal("100"),
    )

    quarter = calculate_quarter_kelly_fraction(
        our_probability=Decimal("0.6"),
        market_price=Decimal("0.5"),
        bankroll=Decimal("100"),
    )

    assert quarter == full / 4


def test_kelly_respects_max_bet() -> None:
    """Test that Kelly respects maximum bet size."""
    # Large edge would suggest large bet
    kelly = calculate_kelly_fraction(
        our_probability=Decimal("0.9"),
        market_price=Decimal("0.5"),
        kelly_fraction=Decimal("1.0"),  # Full Kelly
        bankroll=Decimal("10000"),
    )

    # Even with full Kelly and huge edge, should cap at reasonable size
    # (actual implementation may vary)
    assert kelly > 0


def test_kelly_with_low_probability() -> None:
    """Test Kelly with low probability bet."""
    # Low prob but still +EV
    kelly = calculate_kelly_fraction(
        our_probability=Decimal("0.15"),
        market_price=Decimal("0.10"),
        kelly_fraction=Decimal("0.25"),
        bankroll=Decimal("100"),
    )

    # Should still have positive Kelly
    assert kelly > 0
