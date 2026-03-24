"""
Risk management module.

Enforces position limits, daily loss limits, and exposure controls.
All trades must pass risk checks before execution.
"""

from datetime import datetime, timedelta, timezone
from decimal import Decimal

from config import get_settings
from config.constants import DEFAULT_MAX_DAILY_LOSS_RATIO, DEFAULT_MAX_POSITIONS, DEFAULT_MIN_EDGE
from core.models import Market, Position, Signal, Trade
from utils.logger import get_logger

logger = get_logger(__name__)


class RiskManager:
    """
    Manages trading risks and enforces safety limits.

    Features:
    - Position size limits
    - Daily loss limits
    - Maximum number of concurrent positions
    - Per-market exposure limits
    - Minimum edge validation
    """

    def __init__(self) -> None:
        """Initialize the risk manager."""
        self.settings = get_settings()
        self.daily_loss_start = Decimal("0")
        self.daily_pnl = Decimal("0")
        self.last_reset_date = datetime.now(timezone.utc).date()

        # Track positions and exposure
        self.open_positions: dict[str, Position] = {}
        self.market_exposure: dict[str, Decimal] = {}

    def reset_daily_limits(self) -> None:
        """Reset daily P&L and loss tracking."""
        self.daily_pnl = Decimal("0")
        self.daily_loss_start = Decimal("0")
        self.last_reset_date = datetime.now(timezone.utc).date()
        logger.info("Daily risk limits reset")

    def check_daily_reset(self) -> None:
        """Check and reset if it's a new day."""
        current_date = datetime.now(timezone.utc).date()
        if current_date > self.last_reset_date:
            self.reset_daily_limits()

    def update_pnl(self, pnl: Decimal) -> None:
        """
        Update daily P&L after a trade.

        Args:
            pnl: Profit or loss amount (positive for profit, negative for loss).
        """
        self.check_daily_reset()
        self.daily_pnl += pnl

        if pnl < 0:
            self.daily_loss_start += abs(pnl)

        logger.info(f"Daily P&L updated: ${self.daily_pnl:.2f} (Loss: ${self.daily_loss_start:.2f})")

    def can_trade(self, signal: Signal) -> tuple[bool, str]:
        """
        Check if a trade signal passes all risk checks.

        Args:
            signal: Trading signal to validate.

        Returns:
            Tuple of (allowed, reason). If not allowed, reason explains why.
        """
        self.check_daily_reset()

        # Check minimum edge
        if signal.edge < self.settings.min_edge:
            return False, f"Edge {signal.edge:.2%} below minimum {self.settings.min_edge:.2%}"

        # Check daily loss limit
        if not self._check_daily_loss_limit():
            return False, f"Daily loss limit reached: ${self.daily_loss_start:.2f}/${self.settings.max_daily_loss:.2f}"

        # Check maximum positions
        if not self._check_max_positions():
            return False, f"Maximum positions reached: {len(self.open_positions)}/{self.settings.max_positions}"

        # Check market exposure
        if not self._check_market_exposure(signal):
            return False, f"Market exposure limit reached for {signal.market_id}"

        # Check position size
        if signal.recommended_size:
            if signal.recommended_size > self.settings.max_bet_size:
                return False, f"Position size ${signal.recommended_size:.2f} exceeds maximum ${self.settings.max_bet_size:.2f}"

        # Check bankroll
        if signal.recommended_size and signal.recommended_size > self.settings.bankroll:
            return False, f"Position size ${signal.recommended_size:.2f} exceeds bankroll ${self.settings.bankroll:.2f}"

        return True, "All risk checks passed"

    def _check_daily_loss_limit(self) -> bool:
        """Check if daily loss limit has been reached."""
        return self.daily_loss_start < self.settings.max_daily_loss

    def _check_max_positions(self) -> bool:
        """Check if maximum number of positions has been reached."""
        return len(self.open_positions) < self.settings.max_positions

    def _check_market_exposure(self, signal: Signal) -> bool:
        """Check if per-market exposure limit would be exceeded."""
        current_exposure = self.market_exposure.get(signal.market_id, Decimal("0"))
        additional_exposure = signal.recommended_size or Decimal("0")

        # Default max exposure per market is 3x max bet size
        max_exposure = self.settings.max_bet_size * 3

        return (current_exposure + additional_exposure) <= max_exposure

    def add_position(self, position: Position) -> None:
        """
        Add a position to tracking.

        Args:
            position: Position to track.
        """
        self.open_positions[position.position_id] = position
        current_exposure = self.market_exposure.get(position.market_id, Decimal("0"))
        self.market_exposure[position.market_id] = current_exposure + position.cost_basis

        logger.info(
            f"Position added: {position.market_question} "
            f"({position.side.value} {position.size} @ ${position.avg_entry_price:.4f})"
        )

    def remove_position(self, position_id: str) -> None:
        """
        Remove a position from tracking.

        Args:
            position_id: Position ID to remove.
        """
        if position_id in self.open_positions:
            position = self.open_positions[position_id]
            current_exposure = self.market_exposure.get(position.market_id, Decimal("0"))
            self.market_exposure[position.market_id] = max(
                Decimal("0"), current_exposure - position.cost_basis
            )

            del self.open_positions[position_id]
            logger.info(f"Position removed: {position_id}")

    def update_position_prices(self, market: Market) -> None:
        """
        Update current prices for all positions in a market.

        Args:
            market: Market with updated prices.
        """
        yes_price = market.best_yes_price
        no_price = market.best_no_price

        for position in self.open_positions.values():
            if position.market_id != market.market_id:
                continue

            if position.side == "LONG" and yes_price:
                position.update_market_price(yes_price)
            elif position.side == "SHORT" and no_price:
                position.update_market_price(no_price)

    def get_position(self, position_id: str) -> Position | None:
        """Get a position by ID."""
        return self.open_positions.get(position_id)

    def get_all_positions(self) -> list[Position]:
        """Get all open positions."""
        return list(self.open_positions.values())

    def get_positions_by_market(self, market_id: str) -> list[Position]:
        """Get all positions for a specific market."""
        return [p for p in self.open_positions.values() if p.market_id == market_id]

    def calculate_portfolio_value(self) -> Decimal:
        """
        Calculate current portfolio value including unrealized P&L.

        Returns:
            Total portfolio value.
        """
        total_value = Decimal("0")

        for position in self.open_positions.values():
            if position.current_value:
                total_value += position.current_value
            else:
                total_value += position.cost_basis

        return total_value

    def calculate_total_exposure(self) -> Decimal:
        """
        Calculate total exposure across all positions.

        Returns:
            Total exposure in USDC.
        """
        return sum(p.cost_basis for p in self.open_positions.values())

    def get_risk_metrics(self) -> dict[str, any]:
        """
        Get current risk metrics.

        Returns:
            Dictionary with risk metrics.
        """
        self.check_daily_reset()

        portfolio_value = self.calculate_portfolio_value()
        total_exposure = self.calculate_total_exposure()

        return {
            "daily_pnl": float(self.daily_pnl),
            "daily_loss": float(self.daily_loss_start),
            "daily_loss_limit": float(self.settings.max_daily_loss),
            "daily_loss_remaining": float(self.settings.max_daily_loss - self.daily_loss_start),
            "open_positions": len(self.open_positions),
            "max_positions": self.settings.max_positions,
            "portfolio_value": float(portfolio_value),
            "total_exposure": float(total_exposure),
            "bankroll": float(self.settings.bankroll),
            "exposure_pct": float(total_exposure / self.settings.bankroll * 100) if self.settings.bankroll > 0 else 0,
            "market_exposure": {k: float(v) for k, v in self.market_exposure.items()},
        }

    def is_trading_allowed(self) -> bool:
        """
        Check if trading is currently allowed.

        Returns:
            True if trading is allowed.
        """
        self.check_daily_reset()

        # Check daily loss limit
        if not self._check_daily_loss_limit():
            logger.warning("Trading blocked: Daily loss limit reached")
            return False

        # Check max positions
        if not self._check_max_positions():
            logger.warning("Trading blocked: Maximum positions reached")
            return False

        return True

    def should_stop_trading(self) -> bool:
        """
        Check if trading should be stopped due to risk limits.

        Returns:
            True if trading should be stopped.
        """
        return not self.is_trading_allowed()

    def validate_bet_size(
        self,
        size: Decimal,
        market_price: Decimal,
        our_probability: Decimal,
    ) -> tuple[bool, str]:
        """
        Validate a bet size against risk parameters.

        Args:
            size: Proposed bet size.
            market_price: Current market price.
            our_probability: Our estimated probability.

        Returns:
            Tuple of (valid, reason).
        """
        # Check against max bet size
        if size > self.settings.max_bet_size:
            return False, f"Bet size ${size:.2f} exceeds maximum ${self.settings.max_bet_size:.2f}"

        # Check against bankroll
        if size > self.settings.bankroll:
            return False, f"Bet size ${size:.2f} exceeds bankroll ${self.settings.bankroll:.2f}"

        # Check potential loss
        potential_loss = size * market_price
        if potential_loss > self.settings.max_bet_size:
            return False, f"Potential loss ${potential_loss:.2f} exceeds maximum ${self.settings.max_bet_size:.2f}"

        return True, "Bet size validated"

    def calculate_max_bet_size(
        self,
        market_price: Decimal,
        our_probability: Decimal,
        kelly_fraction: Decimal | None = None,
    ) -> Decimal:
        """
        Calculate maximum bet size based on Kelly and risk limits.

        Args:
            market_price: Current market price.
            our_probability: Our estimated probability.
            kelly_fraction: Kelly fraction to use (defaults to settings).

        Returns:
            Maximum recommended bet size.
        """
        from utils.kelly import calculate_kelly_fraction

        kelly_frac = kelly_fraction or self.settings.kelly_fraction

        # Calculate Kelly suggested size
        kelly_size = calculate_kelly_fraction(
            our_probability,
            market_price,
            kelly_frac,
            self.settings.bankroll,
        )

        # Cap at max bet size
        max_size = min(kelly_size, self.settings.max_bet_size)

        # Ensure minimum size
        min_size = Decimal("1.00")
        if max_size < min_size:
            return Decimal("0")

        return max_size

    def close_all_positions(self) -> list[str]:
        """
        Close all tracked positions.

        Returns:
            List of closed position IDs.
        """
        position_ids = list(self.open_positions.keys())
        for position_id in position_ids:
            self.remove_position(position_id)

        logger.info(f"Closed all positions: {len(position_ids)}")
        return position_ids


# Global risk manager instance
_risk_manager: RiskManager | None = None


def get_risk_manager() -> RiskManager:
    """Get the global risk manager instance."""
    global _risk_manager
    if _risk_manager is None:
        _risk_manager = RiskManager()
    return _risk_manager
