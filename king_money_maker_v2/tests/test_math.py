"""Tests for math helper functions."""

from decimal import Decimal

import pytest

from utils.math_helpers import (
    calculate_expected_value,
    calculate_implied_probability,
    calculate_roi,
    calculate_edge,
    price_to_probability,
    probability_to_price,
    calculate_value_probability,
    calculate_win_rate,
)


def test_calculate_expected_value() -> None:
    """Test expected value calculation."""
    # +EV bet
    ev = calculate_expected_value(
        probability=Decimal("0.6"),
        market_price=Decimal("0.5"),
        stake=Decimal("100"),
    )
    assert ev == Decimal("10")  # (0.6 * 50) - (0.4 * 50) = 30 - 20 = 10

    # -EV bet: we think 30% chance YES, market says 60% YES → clearly -EV buying YES
    ev = calculate_expected_value(
        probability=Decimal("0.3"),
        market_price=Decimal("0.6"),
        stake=Decimal("100"),
    )
    assert ev < 0

    # Break-even
    ev = calculate_expected_value(
        probability=Decimal("0.5"),
        market_price=Decimal("0.5"),
        stake=Decimal("100"),
    )
    assert ev == Decimal("0")


def test_calculate_implied_probability() -> None:
    """Test implied probability calculation."""
    prob = calculate_implied_probability(Decimal("0.65"))
    assert prob == Decimal("0.65")

    prob = calculate_implied_probability(Decimal("0.10"))
    assert prob == Decimal("0.10")

    # Edge cases
    prob = calculate_implied_probability(Decimal("0"))
    assert prob == Decimal("0.01")

    prob = calculate_implied_probability(Decimal("1"))
    assert prob == Decimal("0.99")


def test_calculate_roi() -> None:
    """Test ROI calculation."""
    # Long profit
    roi = calculate_roi(
        entry_price=Decimal("0.5"),
        exit_price=Decimal("0.6"),
        side="BUY",
    )
    assert roi == Decimal("20.00")

    # Long loss
    roi = calculate_roi(
        entry_price=Decimal("0.5"),
        exit_price=Decimal("0.4"),
        side="BUY",
    )
    assert roi == Decimal("-20.00")

    # Short profit
    roi = calculate_roi(
        entry_price=Decimal("0.6"),
        exit_price=Decimal("0.5"),
        side="SELL",
    )
    assert abs(roi - Decimal("16.67")) < Decimal("0.01")


def test_calculate_edge() -> None:
    """Test edge calculation."""
    edge = calculate_edge(
        our_probability=Decimal("0.6"),
        market_price=Decimal("0.5"),
    )
    assert edge == Decimal("0.10")

    # Negative edge
    edge = calculate_edge(
        our_probability=Decimal("0.4"),
        market_price=Decimal("0.5"),
    )
    assert edge == Decimal("-0.10")


def test_price_to_probability() -> None:
    """Test price to probability conversion."""
    prob = price_to_probability(Decimal("0.65"))
    assert prob == Decimal("0.65")


def test_probability_to_price() -> None:
    """Test probability to price conversion."""
    price = probability_to_price(Decimal("0.65"))
    assert price == Decimal("0.65")


def test_calculate_value_probability() -> None:
    """Test value probability calculation."""
    # Profitable trade
    result = calculate_value_probability(
        buy_price=Decimal("0.45"),
        sell_price=Decimal("0.56"),
        transaction_cost=Decimal("0.001"),
    )
    assert result is not None
    assert result > Decimal("0.10")

    # Unprofitable trade
    result = calculate_value_probability(
        buy_price=Decimal("0.50"),
        sell_price=Decimal("0.50"),
        transaction_cost=Decimal("0.001"),
    )
    assert result is None  # No value after fees


def test_calculate_win_rate() -> None:
    """Test win rate calculation."""
    trades = [True, False, True, True, False]
    win_rate = calculate_win_rate(trades)
    assert win_rate == Decimal("0.6")

    # Empty list
    win_rate = calculate_win_rate([])
    assert win_rate == Decimal("0")

    # All wins
    trades = [True, True, True]
    win_rate = calculate_win_rate(trades)
    assert win_rate == Decimal("1")
