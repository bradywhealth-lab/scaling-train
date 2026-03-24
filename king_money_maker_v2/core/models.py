"""
Core Pydantic models for King Money Maker v2.

Defines all data structures used throughout the application.
All models use pydantic v2 for validation and serialization.
"""

from datetime import datetime, timezone
from decimal import Decimal
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field, field_validator


class MarketType(str, Enum):
    """Types of markets on Polymarket."""

    BINARY = "binary"
    CATEGORICAL = "categorical"
    SCALAR = "scalar"


class OrderSide(str, Enum):
    """Side of an order."""

    BUY = "BUY"
    SELL = "SELL"


class OrderStatus(str, Enum):
    """Status of an order."""

    PENDING = "pending"
    OPEN = "open"
    FILLED = "filled"
    CANCELLED = "cancelled"
    REJECTED = "rejected"
    EXPIRED = "expired"


class TradeSide(str, Enum):
    """Side of a trade."""

    BUY = "BUY"
    SELL = "SELL"


class PositionSide(str, Enum):
    """Side of a position."""

    LONG = "LONG"  # Owning YES shares
    SHORT = "SHORT"  # Owning NO shares


class SignalType(str, Enum):
    """Type of trading signal."""

    BUY = "BUY"
    SELL = "SELL"
    HOLD = "HOLD"


class OrderBookLevel(BaseModel):
    """A single level in the order book."""

    price: Decimal = Field(..., ge=0, le=1, description="Price of this level (0-1)")
    size: Decimal = Field(..., ge=0, description="Total size at this price level")

    def __str__(self) -> str:
        return f"{self.price:.4f} @ {self.size:.2f}"


class OrderBook(BaseModel):
    """Order book for a specific outcome token."""

    token_id: str = Field(..., description="Token ID for this outcome")
    outcome: str = Field(..., description="Outcome name (e.g., 'Yes', 'No')")
    bids: list[OrderBookLevel] = Field(default_factory=list, description="Buy orders")
    asks: list[OrderBookLevel] = Field(default_factory=list, description="Sell orders")
    last_updated: datetime = Field(default_factory=datetime.utcnow, description="Last update time")

    @property
    def best_bid(self) -> OrderBookLevel | None:
        """Get the highest bid price."""
        return max(self.bids, key=lambda x: x.price) if self.bids else None

    @property
    def best_ask(self) -> OrderBookLevel | None:
        """Get the lowest ask price."""
        return min(self.asks, key=lambda x: x.price) if self.asks else None

    @property
    def spread(self) -> Decimal | None:
        """Get the bid-ask spread."""
        if self.best_bid and self.best_ask:
            return self.best_ask.price - self.best_bid.price
        return None

    @property
    def mid_price(self) -> Decimal | None:
        """Get the mid price."""
        if self.best_bid and self.best_ask:
            return (self.best_bid.price + self.best_ask.price) / 2
        return None


class Market(BaseModel):
    """
    Represents a Polymarket market.

    Contains all relevant market data including prices, volume,
    and metadata needed for trading decisions.
    """

    condition_id: str = Field(..., description="Unique condition ID")
    market_id: str = Field(..., description="Unique market ID")
    question: str = Field(..., description="Market question")
    description: str | None = Field(None, description="Additional market description")
    outcomes: list[str] = Field(..., description="List of possible outcomes")
    outcome_tokens: dict[str, str] = Field(
        ..., description="Mapping of outcome name to token ID"
    )
    market_type: MarketType = Field(..., description="Type of market")
    status: str = Field(default="open", description="Market status")
    end_time: datetime | None = Field(None, description="Market end/close time")

    # Price data
    best_yes_price: Decimal | None = Field(None, ge=0, le=1, description="Current best YES price")
    best_no_price: Decimal | None = Field(None, ge=0, le=1, description="Current best NO price")
    yes_orderbook: OrderBook | None = Field(None, description="YES outcome order book")
    no_orderbook: OrderBook | None = Field(None, description="NO outcome order book")

    # Volume data
    volume_24h: Decimal = Field(default=Decimal("0"), ge=0, description="24h trading volume")
    volume_total: Decimal = Field(default=Decimal("0"), ge=0, description="Total trading volume")

    # Liquidity
    liquidity: Decimal = Field(default=Decimal("0"), ge=0, description="Available liquidity")

    # Metadata
    slug: str | None = Field(None, description="URL slug")
    icon: str | None = Field(None, description="Market icon URL")
    tags: list[str] = Field(default_factory=list, description="Market category tags")

    # Timestamps
    created_at: datetime | None = Field(None, description="When the market was created")
    last_updated: datetime = Field(default_factory=datetime.utcnow, description="Last update time")

    @field_validator("outcome_tokens")
    @classmethod
    def validate_outcome_tokens(cls, v: dict[str, str], info: Any) -> dict[str, str]:
        """Ensure outcome tokens match outcomes."""
        outcomes = info.data.get("outcomes", [])
        if outcomes and set(v.keys()) != set(outcomes):
            raise ValueError("outcome_tokens keys must match outcomes")
        return v

    @property
    def implied_probability(self) -> Decimal | None:
        """Get the implied probability from best prices."""
        if self.best_yes_price is not None:
            return self.best_yes_price
        return None

    @property
    def is_binary(self) -> bool:
        """Check if this is a binary market."""
        return self.market_type == MarketType.BINARY

    @property
    def is_resolved(self) -> bool:
        """Check if the market is resolved."""
        return self.status in ("closed", "settled", "resolved")

    @property
    def is_open(self) -> bool:
        """Check if the market is open for trading."""
        return self.status == "open"

    @property
    def time_remaining(self) -> float | None:
        """Get seconds remaining until market close."""
        if self.end_time:
            return (self.end_time - datetime.now(timezone.utc)).total_seconds()
        return None

    def get_orderbook(self, outcome: str) -> OrderBook | None:
        """Get order book for a specific outcome."""
        if outcome.lower() == "yes":
            return self.yes_orderbook
        elif outcome.lower() == "no":
            return self.no_orderbook
        return None


class Order(BaseModel):
    """Represents an order placed on the CLOB."""

    order_id: str | None = Field(None, description="Order ID from CLOB")
    market_id: str = Field(..., description="Market ID")
    token_id: str = Field(..., description="Token ID to trade")
    side: OrderSide = Field(..., description="Order side (BUY/SELL)")
    price: Decimal = Field(..., gt=0, le=1, description="Limit price")
    size: Decimal = Field(..., gt=0, description="Order size in tokens")
    status: OrderStatus = Field(default=OrderStatus.PENDING, description="Order status")
    filled_size: Decimal = Field(default=Decimal("0"), ge=0, description="Amount filled")

    # Timestamps
    created_at: datetime = Field(default_factory=datetime.utcnow, description="Order creation time")
    updated_at: datetime = Field(default_factory=datetime.utcnow, description="Last update time")
    filled_at: datetime | None = Field(None, description="When the order was filled")

    # Execution details
    avg_fill_price: Decimal | None = Field(None, ge=0, le=1, description="Average fill price")
    transaction_hash: str | None = Field(None, description="On-chain transaction hash")

    @property
    def is_active(self) -> bool:
        """Check if order is still active."""
        return self.status in (OrderStatus.PENDING, OrderStatus.OPEN)

    @property
    def is_filled(self) -> bool:
        """Check if order is completely filled."""
        return self.status == OrderStatus.FILLED

    @property
    def fill_ratio(self) -> Decimal:
        """Get the ratio of order filled."""
        if self.size == 0:
            return Decimal("0")
        return self.filled_size / self.size


class Trade(BaseModel):
    """Represents a completed trade."""

    trade_id: str = Field(..., description="Unique trade ID")
    market_id: str = Field(..., description="Market ID")
    market_question: str = Field(..., description="Market question")
    token_id: str = Field(..., description="Token ID traded")
    side: TradeSide = Field(..., description="Trade side (BUY/SELL)")
    price: Decimal = Field(..., gt=0, le=1, description="Execution price")
    size: Decimal = Field(..., gt=0, description="Trade size")
    value: Decimal = Field(..., ge=0, description="Total value in USDC")

    # Strategy information
    strategy: str = Field(..., description="Strategy that generated this trade")
    signal: SignalType = Field(..., description="Signal type")

    # Probability and edge
    market_price: Decimal = Field(..., ge=0, le=1, description="Market price at trade time")
    our_probability: Decimal = Field(..., ge=0, le=1, description="Our estimated probability")
    edge: Decimal = Field(..., description="Expected edge (EV)")

    # Timestamps
    executed_at: datetime = Field(default_factory=datetime.utcnow, description="Execution time")
    transaction_hash: str | None = Field(None, description="On-chain transaction hash")

    # Copy trading
    is_copy_trade: bool = Field(default=False, description="If this is a copy trade")
    source_wallet: str | None = Field(None, description="Source wallet for copy trades")

    @property
    def potential_profit(self) -> Decimal:
        """Calculate potential profit if trade wins."""
        if self.side == TradeSide.BUY:
            return (Decimal("1") - self.price) * self.size
        else:  # SELL
            return self.price * self.size

    @property
    def potential_loss(self) -> Decimal:
        """Calculate potential loss if trade loses."""
        if self.side == TradeSide.BUY:
            return self.price * self.size
        else:  # SELL
            return (Decimal("1") - self.price) * self.size


class Position(BaseModel):
    """Represents an open position."""

    position_id: str = Field(..., description="Unique position ID")
    market_id: str = Field(..., description="Market ID")
    market_question: str = Field(..., description="Market question")
    token_id: str = Field(..., description="Token ID held")
    outcome: str = Field(..., description="Outcome name")
    side: PositionSide = Field(..., description="Position side (LONG/SHORT)")

    # Position details
    size: Decimal = Field(..., gt=0, description="Position size in tokens")
    avg_entry_price: Decimal = Field(..., gt=0, le=1, description="Average entry price")
    cost_basis: Decimal = Field(..., ge=0, description="Total cost in USDC")

    # Current value
    current_price: Decimal | None = Field(None, ge=0, le=1, description="Current market price")
    current_value: Decimal | None = Field(None, ge=0, description="Current value in USDC")

    # P&L
    unrealized_pnl: Decimal | None = Field(None, description="Unrealized P&L")
    unrealized_pnl_pct: Decimal | None = Field(None, description="Unrealized P&L percentage")

    # Timestamps
    opened_at: datetime = Field(default_factory=datetime.utcnow, description="Position open time")
    updated_at: datetime = Field(default_factory=datetime.utcnow, description="Last update time")

    # Strategy info
    strategy: str = Field(..., description="Strategy that opened this position")

    # Exit conditions
    take_profit_price: Decimal | None = Field(None, gt=0, le=1, description="Take profit price")
    stop_loss_price: Decimal | None = Field(None, gt=0, le=1, description="Stop loss price")

    def calculate_unrealized_pnl(self, current_price: Decimal) -> tuple[Decimal, Decimal]:
        """
        Calculate unrealized P&L at a given price.

        Returns:
            Tuple of (pnl_amount, pnl_percentage)
        """
        if self.side == PositionSide.LONG:
            pnl = (current_price - self.avg_entry_price) * self.size
            pnl_pct = ((current_price - self.avg_entry_price) / self.avg_entry_price) * 100
        else:  # SHORT
            pnl = (self.avg_entry_price - current_price) * self.size
            pnl_pct = ((self.avg_entry_price - current_price) / self.avg_entry_price) * 100

        return pnl, pnl_pct

    def update_market_price(self, price: Decimal) -> None:
        """Update current price and recalculate P&L."""
        self.current_price = price
        pnl, pnl_pct = self.calculate_unrealized_pnl(price)
        self.unrealized_pnl = pnl
        self.unrealized_pnl_pct = pnl_pct
        self.updated_at = datetime.now(timezone.utc)

        # Current value = cost basis + unrealized P&L
        self.current_value = self.cost_basis + pnl

    @property
    def should_take_profit(self) -> bool:
        """Check if take profit should be triggered."""
        if self.take_profit_price and self.current_price:
            if self.side == PositionSide.LONG:
                return self.current_price >= self.take_profit_price
            else:
                return self.current_price <= self.take_profit_price
        return False

    @property
    def should_stop_loss(self) -> bool:
        """Check if stop loss should be triggered."""
        if self.stop_loss_price and self.current_price:
            if self.side == PositionSide.LONG:
                return self.current_price <= self.stop_loss_price
            else:
                return self.current_price >= self.stop_loss_price
        return False


class Signal(BaseModel):
    """
    Represents a trading signal generated by a strategy.

    Contains all information needed to evaluate and execute a trade.
    """

    signal_id: str = Field(..., description="Unique signal ID")
    strategy: str = Field(..., description="Strategy that generated this signal")
    signal_type: SignalType = Field(..., description="Signal type (BUY/SELL/HOLD)")
    market_id: str = Field(..., description="Target market ID")
    market_question: str = Field(..., description="Market question")

    # Price and probability
    market_price: Decimal = Field(..., ge=0, le=1, description="Current market price")
    our_probability: Decimal = Field(..., ge=0, le=1, description="Our estimated probability")
    confidence: Decimal = Field(
        default=Decimal("0.5"),
        ge=0,
        le=1,
        description="Confidence in our estimate (0-1)",
    )

    # Edge and sizing
    edge: Decimal = Field(..., description="Expected edge (EV)")
    kelly_fraction: Decimal | None = Field(None, ge=0, description="Kelly suggested fraction")
    recommended_size: Decimal | None = Field(None, gt=0, description="Recommended position size")

    # Token to trade
    token_id: str = Field(..., description="Token ID to trade")
    outcome: str = Field(..., description="Outcome name")
    side: TradeSide = Field(..., description="Trade side")

    # Reasoning
    reasoning: str = Field(..., description="Explanation of the signal")

    # Timing
    generated_at: datetime = Field(default_factory=datetime.utcnow, description="Signal generation time")
    expires_at: datetime | None = Field(None, description="Signal expiration time")

    # Metadata
    metadata: dict[str, Any] = Field(default_factory=dict, description="Additional signal data")

    @property
    def is_valid(self) -> bool:
        """Check if signal is still valid."""
        if self.expires_at:
            return datetime.now(timezone.utc) < self.expires_at
        return True

    @property
    def expected_value(self) -> Decimal:
        """Calculate expected value of the trade."""
        if self.side == TradeSide.BUY:
            win_amount = (Decimal("1") - self.market_price) * self.recommended_size if self.recommended_size else Decimal("0")
            loss_amount = self.market_price * self.recommended_size if self.recommended_size else Decimal("0")
        else:  # SELL
            win_amount = self.market_price * self.recommended_size if self.recommended_size else Decimal("0")
            loss_amount = (Decimal("1") - self.market_price) * self.recommended_size if self.recommended_size else Decimal("0")

        return (self.our_probability * win_amount) - ((Decimal("1") - self.our_probability) * loss_amount)

    @property
    def odds(self) -> str:
        """Get odds as a string (e.g., '3:2')."""
        if self.market_price == 0:
            return "∞:1"
        decimal_odds = Decimal("1") / self.market_price
        return f"{decimal_odds:.2f}:1"
