"""Tests for Pydantic models."""

from decimal import Decimal
from datetime import datetime

import pytest
from pydantic import ValidationError

from core.models import (
    Market,
    Order,
    Trade,
    Position,
    Signal,
    OrderBookLevel,
    OrderBook,
    SignalType,
    TradeSide,
    OrderSide,
    OrderStatus,
    PositionSide,
    MarketType,
)


def test_order_book_level_creation() -> None:
    """Test creating an order book level."""
    level = OrderBookLevel(
        price=Decimal("0.5"),
        size=Decimal("100"),
    )

    assert level.price == Decimal("0.5")
    assert level.size == Decimal("100")


def test_order_book_level_validation() -> None:
    """Test order book level validation."""
    # Invalid price (negative)
    with pytest.raises(ValidationError):
        OrderBookLevel(price=Decimal("-0.1"), size=Decimal("100"))

    # Invalid price (> 1)
    with pytest.raises(ValidationError):
        OrderBookLevel(price=Decimal("1.5"), size=Decimal("100"))


def test_order_book_creation() -> None:
    """Test creating an order book."""
    bids = [
        OrderBookLevel(price=Decimal("0.45"), size=Decimal("100")),
        OrderBookLevel(price=Decimal("0.40"), size=Decimal("200")),
    ]
    asks = [
        OrderBookLevel(price=Decimal("0.55"), size=Decimal("100")),
        OrderBookLevel(price=Decimal("0.60"), size=Decimal("150")),
    ]

    book = OrderBook(
        token_id="test_token",
        outcome="Yes",
        bids=bids,
        asks=asks,
    )

    assert book.best_bid.price == Decimal("0.45")
    assert book.best_ask.price == Decimal("0.55")
    assert book.spread == Decimal("0.10")
    assert book.mid_price == Decimal("0.50")


def test_market_creation() -> None:
    """Test creating a market."""
    market = Market(
        condition_id="test_condition",
        market_id="test_market",
        question="Will it rain tomorrow?",
        outcomes=["Yes", "No"],
        outcome_tokens={"Yes": "token_yes", "No": "token_no"},
        market_type=MarketType.BINARY,
        best_yes_price=Decimal("0.6"),
        best_no_price=Decimal("0.4"),
    )

    assert market.market_id == "test_market"
    assert market.is_binary is True
    assert market.is_open is True
    assert market.implied_probability == Decimal("0.6")


def test_signal_creation() -> None:
    """Test creating a signal."""
    signal = Signal(
        signal_id="test_signal",
        strategy="test_strategy",
        signal_type=SignalType.BUY,
        market_id="test_market",
        market_question="Test question?",
        market_price=Decimal("0.5"),
        our_probability=Decimal("0.6"),
        confidence=Decimal("0.7"),
        edge=Decimal("0.1"),
        kelly_fraction=Decimal("0.25"),
        recommended_size=Decimal("10"),
        token_id="token_yes",
        outcome="Yes",
        side=TradeSide.BUY,
        reasoning="Test reasoning",
    )

    assert signal.strategy == "test_strategy"
    assert signal.edge == Decimal("0.1")
    assert signal.recommended_size == Decimal("10")


def test_signal_expected_value() -> None:
    """Test signal expected value calculation."""
    signal = Signal(
        signal_id="test",
        strategy="test",
        signal_type=SignalType.BUY,
        market_id="test",
        market_question="Test",
        market_price=Decimal("0.5"),
        our_probability=Decimal("0.6"),
        confidence=Decimal("0.5"),
        edge=Decimal("0.1"),
        recommended_size=Decimal("10"),
        token_id="token",
        outcome="Yes",
        side=TradeSide.BUY,
        reasoning="Test",
    )

    # EV for BUY at 0.5 with 0.6 probability
    # Win: (1 - 0.5) * 10 = 5
    # Loss: 0.5 * 10 = 5
    # EV = (0.6 * 5) - (0.4 * 5) = 3 - 2 = 1
    ev = signal.expected_value
    assert ev == pytest.approx(Decimal("1"), 0.01)


def test_trade_creation() -> None:
    """Test creating a trade."""
    trade = Trade(
        trade_id="test_trade",
        market_id="test_market",
        market_question="Test question?",
        token_id="token_yes",
        side=TradeSide.BUY,
        price=Decimal("0.5"),
        size=Decimal("10"),
        value=Decimal("5"),
        strategy="test_strategy",
        signal=SignalType.BUY,
        market_price=Decimal("0.5"),
        our_probability=Decimal("0.6"),
        edge=Decimal("0.1"),
    )

    assert trade.trade_id == "test_trade"
    assert trade.side == TradeSide.BUY
    assert trade.value == Decimal("5")


def test_trade_potential_profit() -> None:
    """Test trade potential profit calculation."""
    trade = Trade(
        trade_id="test",
        market_id="test",
        market_question="Test",
        token_id="token",
        side=TradeSide.BUY,
        price=Decimal("0.5"),
        size=Decimal("10"),
        value=Decimal("5"),
        strategy="test",
        signal=SignalType.BUY,
        market_price=Decimal("0.5"),
        our_probability=Decimal("0.6"),
        edge=Decimal("0.1"),
    )

    # BUY at 0.5: profit if win = (1 - 0.5) * 10 = 5
    assert trade.potential_profit == Decimal("5")
    # Loss if lose = 0.5 * 10 = 5
    assert trade.potential_loss == Decimal("5")


def test_position_creation() -> None:
    """Test creating a position."""
    position = Position(
        position_id="test_position",
        market_id="test_market",
        market_question="Test question?",
        token_id="token_yes",
        outcome="Yes",
        side=PositionSide.LONG,
        size=Decimal("10"),
        avg_entry_price=Decimal("0.5"),
        cost_basis=Decimal("5"),
        strategy="test_strategy",
    )

    assert position.side == PositionSide.LONG
    assert position.cost_basis == Decimal("5")


def test_position_unrealized_pnl() -> None:
    """Test position unrealized P&L calculation."""
    position = Position(
        position_id="test",
        market_id="test",
        market_question="Test",
        token_id="token",
        outcome="Yes",
        side=PositionSide.LONG,
        size=Decimal("10"),
        avg_entry_price=Decimal("0.5"),
        cost_basis=Decimal("5"),
        strategy="test",
    )

    # Update to current price 0.6
    position.update_market_price(Decimal("0.6"))

    # P&L = (0.6 - 0.5) * 10 = 1
    assert position.unrealized_pnl == Decimal("1")
    assert position.unrealized_pnl_pct == pytest.approx(Decimal("20"), 0.1)


def test_position_take_profit() -> None:
    """Test take profit trigger."""
    position = Position(
        position_id="test",
        market_id="test",
        market_question="Test",
        token_id="token",
        outcome="Yes",
        side=PositionSide.LONG,
        size=Decimal("10"),
        avg_entry_price=Decimal("0.5"),
        cost_basis=Decimal("5"),
        strategy="test",
        take_profit_price=Decimal("0.6"),
    )

    # Below take profit
    position.update_market_price(Decimal("0.55"))
    assert position.should_take_profit is False

    # At take profit
    position.update_market_price(Decimal("0.6"))
    assert position.should_take_profit is True


def test_order_creation() -> None:
    """Test creating an order."""
    order = Order(
        order_id="test_order",
        market_id="test_market",
        token_id="token_yes",
        side=OrderSide.BUY,
        price=Decimal("0.5"),
        size=Decimal("10"),
        status=OrderStatus.OPEN,
    )

    assert order.is_active is True
    assert order.is_filled is False
