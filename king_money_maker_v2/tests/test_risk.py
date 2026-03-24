"""Tests for risk management."""

from decimal import Decimal
from datetime import datetime

import pytest

from core.models import Market, Signal, SignalType, TradeSide
from core.risk import RiskManager


@pytest.fixture
def risk_manager() -> RiskManager:
    """Create a risk manager for testing."""
    manager = RiskManager()
    manager.settings.bankroll = Decimal("100")
    manager.settings.max_bet_size = Decimal("10")
    manager.settings.max_daily_loss = Decimal("25")
    manager.settings.max_positions = 5
    manager.settings.min_edge = Decimal("0.05")
    return manager


@pytest.fixture
def sample_market() -> Market:
    """Create a sample market for testing."""
    return Market(
        condition_id="test_condition",
        market_id="test_market",
        question="Test market question?",
        outcomes=["Yes", "No"],
        outcome_tokens={"Yes": "token_yes", "No": "token_no"},
        market_type="binary",
        best_yes_price=Decimal("0.5"),
        best_no_price=Decimal("0.5"),
        liquidity=Decimal("1000"),
        volume_24h=Decimal("5000"),
    )


@pytest.fixture
def sample_signal(sample_market: Market) -> Signal:
    """Create a sample signal for testing."""
    return Signal(
        signal_id="test_signal",
        strategy="test_strategy",
        signal_type=SignalType.BUY,
        market_id=sample_market.market_id,
        market_question=sample_market.question,
        market_price=Decimal("0.5"),
        our_probability=Decimal("0.6"),
        confidence=Decimal("0.7"),
        edge=Decimal("0.1"),
        kelly_fraction=Decimal("0.25"),
        recommended_size=Decimal("5"),
        token_id="token_yes",
        outcome="Yes",
        side=TradeSide.BUY,
        reasoning="Test reasoning",
    )


def test_can_trade_with_good_signal(risk_manager: RiskManager, sample_signal: Signal) -> None:
    """Test that a good signal passes risk checks."""
    can_trade, reason = risk_manager.can_trade(sample_signal)
    assert can_trade is True
    assert "All risk checks passed" in reason


def test_can_trade_fails_with_low_edge(risk_manager: RiskManager, sample_market: Market) -> None:
    """Test that low edge signals are rejected."""
    signal = Signal(
        signal_id="low_edge_signal",
        strategy="test",
        signal_type=SignalType.BUY,
        market_id=sample_market.market_id,
        market_question=sample_market.question,
        market_price=Decimal("0.5"),
        our_probability=Decimal("0.52"),
        confidence=Decimal("0.5"),
        edge=Decimal("0.02"),  # Below min_edge of 0.05
        kelly_fraction=Decimal("0.25"),
        recommended_size=Decimal("5"),
        token_id="token_yes",
        outcome="Yes",
        side=TradeSide.BUY,
        reasoning="Test",
    )

    can_trade, reason = risk_manager.can_trade(signal)
    assert can_trade is False
    assert "below minimum" in reason.lower()


def test_can_trade_fails_with_large_size(risk_manager: RiskManager, sample_signal: Signal) -> None:
    """Test that oversized bets are rejected."""
    sample_signal.recommended_size = Decimal("15")  # Above max_bet_size

    can_trade, reason = risk_manager.can_trade(sample_signal)
    assert can_trade is False
    assert "exceeds maximum" in reason.lower()


def test_can_trade_fails_daily_loss_limit(risk_manager: RiskManager, sample_signal: Signal) -> None:
    """Test that trading stops when daily loss limit is reached."""
    # Set daily loss to limit
    risk_manager.daily_loss_start = risk_manager.settings.max_daily_loss

    can_trade, reason = risk_manager.can_trade(sample_signal)
    assert can_trade is False
    assert "daily loss limit" in reason.lower()


def test_add_position(risk_manager: RiskManager, sample_market: Market) -> None:
    """Test adding a position to tracking."""
    from core.models import Position, PositionSide

    position = Position(
        position_id="test_position",
        market_id=sample_market.market_id,
        market_question=sample_market.question,
        token_id="token_yes",
        outcome="Yes",
        side=PositionSide.LONG,
        size=Decimal("10"),
        avg_entry_price=Decimal("0.5"),
        cost_basis=Decimal("5"),
        strategy="test_strategy",
    )

    risk_manager.add_position(position)

    assert "test_position" in risk_manager.open_positions
    assert len(risk_manager.open_positions) == 1


def test_remove_position(risk_manager: RiskManager) -> None:
    """Test removing a position."""
    from core.models import Position, PositionSide
    position = Position(
        position_id="test_pos",
        market_id="test_market",
        market_question="Test market?",
        token_id="token_abc",
        outcome="YES",
        side=PositionSide.LONG,
        size=Decimal("20"),
        avg_entry_price=Decimal("0.5"),
        cost_basis=Decimal("10"),
        strategy="test_strategy",
    )
    risk_manager.open_positions["test_pos"] = position
    risk_manager.market_exposure["test_market"] = Decimal("10")

    risk_manager.remove_position("test_pos")

    assert "test_pos" not in risk_manager.open_positions
    assert risk_manager.market_exposure.get("test_market", Decimal("0")) == Decimal("0")


def test_calculate_max_bet_size(risk_manager: RiskManager) -> None:
    """Test Kelly-based bet size calculation."""
    size = risk_manager.calculate_max_bet_size(
        market_price=Decimal("0.5"),
        our_probability=Decimal("0.6"),
    )

    assert size > 0
    assert size <= risk_manager.settings.max_bet_size


def test_get_risk_metrics(risk_manager: RiskManager) -> None:
    """Test getting risk metrics."""
    metrics = risk_manager.get_risk_metrics()

    assert "daily_pnl" in metrics
    assert "daily_loss" in metrics
    assert "open_positions" in metrics
    assert "max_positions" in metrics
    assert metrics["max_positions"] == 5
