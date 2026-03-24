"""
Trade copier for mirroring trades from target wallets.

Implements various sizing modes: fixed, exact, percent, portfolio, Kelly.
"""

import uuid
from decimal import Decimal
from typing import Optional

from config import get_settings, COPY_SIZING_EXACT, COPY_SIZING_FIXED, COPY_SIZING_KELLY, COPY_SIZING_PERCENT, COPY_SIZING_PORTFOLIO
from config.constants import OUTCOME_YES
from core.models import Market, Signal, SignalType, Trade, TradeSide
from core.risk import RiskManager
from core.portfolio import PortfolioManager
from utils.kelly import calculate_kelly_fraction
from utils.logger import get_logger

logger = get_logger(__name__)


class TradeCopier:
    """
    Copies trades from target wallets with configurable sizing.

    Sizing modes:
    - fixed: Always copy with fixed amount
    - exact: Copy exact same size
    - percent: Copy as percentage of original trade
    - portfolio: Size based on portfolio percentage
    - kelly: Size using Kelly criterion

    Also applies risk limits and exposure controls.
    """

    def __init__(
        self,
        risk_manager: RiskManager,
        portfolio: PortfolioManager,
    ) -> None:
        """Initialize the trade copier."""
        self.settings = get_settings()
        self.risk = risk_manager
        self.portfolio = portfolio
        self.logger = get_logger("copy_trading.copier")

    def calculate_copy_size(
        self,
        original_value: Decimal,
        original_size: Decimal,
        market_price: Decimal,
    ) -> Decimal:
        """
        Calculate position size for copy trade based on mode.

        Args:
            original_value: Original trade value in USDC.
            original_size: Original trade size in tokens.
            market_price: Current market price.

        Returns:
            Calculated copy size in tokens.
        """
        mode = self.settings.copy_sizing

        if mode == COPY_SIZING_FIXED:
            # Fixed amount
            return self._calculate_fixed_size()

        elif mode == COPY_SIZING_EXACT:
            # Exact same size
            return original_size

        elif mode == COPY_SIZING_PERCENT:
            # Percentage of original
            return original_size * (self.settings.copy_percent / 100)

        elif mode == COPY_SIZING_PORTFOLIO:
            # Portfolio percentage
            return self._calculate_portfolio_size()

        elif mode == COPY_SIZING_KELLY:
            # Kelly-based (requires probability estimate)
            # Use market-implied probability conservatively
            our_probability = market_price
            return calculate_kelly_fraction(
                our_probability,
                market_price,
                self.settings.kelly_fraction * Decimal("0.5"),  # Half Kelly for copy trading
                self.settings.bankroll,
            )

        else:
            # Default to fixed
            return self._calculate_fixed_size()

    def _calculate_fixed_size(self) -> Decimal:
        """Calculate size for fixed mode."""
        # Use fixed amount divided by typical price (0.5)
        return self.settings.copy_amount / Decimal("0.5")

    def _calculate_portfolio_size(self) -> Decimal:
        """Calculate size for portfolio mode."""
        # Use 2% of portfolio per trade
        portfolio_value = self.portfolio.calculate_total_value()
        trade_value = portfolio_value * Decimal("0.02")
        return trade_value / Decimal("0.5")  # Assuming ~$0.50 price

    def should_copy_trade(
        self,
        side: TradeSide,
        market: Market,
    ) -> tuple[bool, str]:
        """
        Determine if a trade should be copied.

        Args:
            side: Trade side (BUY/SELL).
            market: Target market.

        Returns:
            Tuple of (should_copy, reason).
        """
        # Check if following this side
        if side == TradeSide.BUY and not self.settings.copy_follow_buys:
            return False, "Not configured to follow buys"

        if side == TradeSide.SELL and not self.settings.copy_follow_sells:
            return False, "Not configured to follow sells"

        # Check market exposure
        current_exposure = self.portfolio.get_exposure_amount(market.market_id)
        if current_exposure >= self.settings.copy_max_per_market:
            return False, f"Max per-market exposure reached: ${current_exposure:.2f}"

        # Check if market is open
        if not market.is_open:
            return False, "Market is closed"

        # Check liquidity
        if market.liquidity < self.settings.copy_amount * 2:
            return False, f"Insufficient liquidity: ${market.liquidity:.2f}"

        return True, "Trade approved for copying"

    def create_copy_signal(
        self,
        original_trade: dict,
        market: Market,
    ) -> Optional[Signal]:
        """
        Create a trading signal from a copy trade.

        Args:
            original_trade: Original trade data from target wallet.
            market: Target market.

        Returns:
            Signal or None if trade should not be copied.
        """
        # Extract trade data
        side = TradeSide.BUY if original_trade.get("side") == "BUY" else TradeSide.SELL
        original_price = Decimal(str(original_trade.get("price", 0)))
        original_size = Decimal(str(original_trade.get("size", 0)))
        original_value = Decimal(str(original_trade.get("value", 0)))

        # Check if we should copy
        should_copy, reason = self.should_copy_trade(side, market)
        if not should_copy:
            self.logger.debug(f"Skipping copy trade: {reason}")
            return None

        # Calculate copy size
        copy_size = self.calculate_copy_size(
            original_value,
            original_size,
            original_price,
        )

        # Apply max limit
        copy_size = min(copy_size, self.settings.max_bet_size)

        # Minimum size check
        if copy_size < Decimal("1.00"):
            return None

        # Get token ID and outcome
        if side == TradeSide.BUY:
            outcome = OUTCOME_YES
        else:
            outcome = "No"

        token_id = market.outcome_tokens.get(outcome, "")
        if not token_id:
            return None

        # Create signal
        # For copy trading, our "probability" is just the market price
        # We're following someone else's analysis, not our own
        signal = Signal(
            signal_id=f"copy_{uuid.uuid4()}",
            strategy="copy_trading",
            signal_type=SignalType.BUY if side == TradeSide.BUY else SignalType.SELL,
            market_id=market.market_id,
            market_question=market.question,
            market_price=original_price,
            our_probability=original_price,  # No edge, following blindly
            confidence=Decimal("0.5"),  # Neutral confidence
            edge=Decimal("0"),  # No independent edge
            kelly_fraction=Decimal("0.25"),
            recommended_size=copy_size,
            token_id=token_id,
            outcome=outcome,
            side=side,
            reasoning=f"Copying trade from {original_trade.get('source_wallet', 'unknown')}: {side.value} {original_size:.4f} @ ${original_price:.4f}",
            metadata={
                "is_copy_trade": True,
                "source_wallet": original_trade.get("source_wallet"),
                "original_size": str(original_size),
                "original_value": str(original_value),
                "copy_mode": self.settings.copy_sizing,
            },
        )

        self.logger.info(
            f"📋 COPY: {market.question[:50]}... "
            f"| {side.value} {copy_size:.4f} @ ${original_price:.4f} "
            f"| Source: {original_trade.get('source_wallet', 'unknown')[:10]}..."
        )

        return signal

    def create_trade_record(
        self,
        signal: Signal,
        order: "Order",
        market: Market,
        source_wallet: str,
    ) -> Trade:
        """
        Create a trade record for a copy trade.

        Args:
            signal: Original signal.
            order: Executed order.
            market: Market data.
            source_wallet: Source wallet address.

        Returns:
            Trade record.
        """
        return Trade(
            trade_id=f"copy_{signal.signal_id}",
            market_id=signal.market_id,
            market_question=signal.market_question,
            token_id=signal.token_id,
            side=signal.side,
            price=order.avg_fill_price or order.price,
            size=order.filled_size or order.size,
            value=(order.avg_fill_price or order.price) * (order.filled_size or order.size),
            strategy="copy_trading",
            signal=signal.signal_type,
            market_price=signal.market_price,
            our_probability=signal.our_probability,
            edge=signal.edge,
            executed_at=order.filled_at or order.created_at,
            transaction_hash=order.transaction_hash,
            is_copy_trade=True,
            source_wallet=source_wallet,
        )
