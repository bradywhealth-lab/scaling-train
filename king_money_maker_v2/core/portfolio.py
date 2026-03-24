"""
Portfolio management and tracking.

Tracks positions, calculates P&L, and manages portfolio state.
"""

from decimal import Decimal
from typing import Optional

from config import get_settings
from core.models import Market, Position, Trade, TradeSide
from utils.logger import get_logger

logger = get_logger(__name__)


class PortfolioManager:
    """
    Manages the trading portfolio.

    Features:
    - Track open positions
    - Calculate realized and unrealized P&L
    - Manage portfolio balance
    - Track trade history
    """

    def __init__(self) -> None:
        """Initialize the portfolio manager."""
        self.settings = get_settings()
        self.positions: dict[str, Position] = {}
        self.trades: list[Trade] = []
        self.balance = self.settings.bankroll
        self.initial_balance = self.settings.bankroll
        self.total_profit = Decimal("0")
        self.total_loss = Decimal("0")
        self.total_fees = Decimal("0")

    def add_position(self, position: Position) -> None:
        """
        Add a position to the portfolio.

        Args:
            position: Position to add.
        """
        self.positions[position.position_id] = position
        self.balance -= position.cost_basis

        logger.info(
            f"Position opened: {position.market_question} "
            f"({position.side.value} {position.size} @ ${position.avg_entry_price:.4f})"
        )

    def update_position(self, market: Market) -> None:
        """
        Update position prices based on current market data.

        Args:
            market: Market with updated prices.
        """
        yes_price = market.best_yes_price
        no_price = market.best_no_price

        for position in self.positions.values():
            if position.market_id != market.market_id:
                continue

            if position.side == "LONG" and yes_price:
                position.update_market_price(yes_price)
            elif position.side == "SHORT" and no_price:
                position.update_market_price(no_price)

    def close_position(
        self,
        position_id: str,
        exit_price: Decimal,
        exit_time: Optional[any] = None,
    ) -> Optional[Trade]:
        """
        Close a position and record the trade.

        Args:
            position_id: Position ID to close.
            exit_price: Exit price.
            exit_time: Optional exit timestamp.

        Returns:
            Trade record if position existed.
        """
        if position_id not in self.positions:
            logger.warning(f"Position not found: {position_id}")
            return None

        position = self.positions[position_id]

        # Calculate P&L
        if position.side == "LONG":
            pnl = (exit_price - position.avg_entry_price) * position.size
        else:  # SHORT
            pnl = (position.avg_entry_price - exit_price) * position.size

        # Update totals
        if pnl > 0:
            self.total_profit += pnl
        else:
            self.total_loss += abs(pnl)

        self.balance += position.cost_basis + pnl

        # Create trade record
        trade = Trade(
            trade_id=f"exit_{position_id}",
            market_id=position.market_id,
            market_question=position.market_question,
            token_id=position.token_id,
            side=TradeSide.SELL if position.side == "LONG" else TradeSide.BUY,
            price=exit_price,
            size=position.size,
            value=position.size * exit_price,
            strategy=position.strategy,
            signal="SELL",
            market_price=exit_price,
            our_probability=Decimal("1") - exit_price,
            edge=Decimal("0"),
        )

        self.trades.append(trade)
        del self.positions[position_id]

        logger.info(
            f"Position closed: {position.market_question} "
            f"P&L: ${pnl:+.2f} (Balance: ${self.balance:.2f})"
        )

        return trade

    def add_trade(self, trade: Trade) -> None:
        """
        Add a trade to history.

        Args:
            trade: Trade to add.
        """
        self.trades.append(trade)

        # Update balance based on trade
        if trade.side == TradeSide.BUY:
            self.balance -= trade.value
        else:
            self.balance += trade.value

    def get_position(self, position_id: str) -> Optional[Position]:
        """Get a position by ID."""
        return self.positions.get(position_id)

    def get_positions_by_market(self, market_id: str) -> list[Position]:
        """Get all positions for a market."""
        return [p for p in self.positions.values() if p.market_id == market_id]

    def get_all_positions(self) -> list[Position]:
        """Get all open positions."""
        return list(self.positions.values())

    def calculate_unrealized_pnl(self) -> Decimal:
        """
        Calculate total unrealized P&L.

        Returns:
            Total unrealized P&L.
        """
        total = Decimal("0")

        for position in self.positions.values():
            if position.unrealized_pnl:
                total += position.unrealized_pnl

        return total

    def calculate_realized_pnl(self) -> Decimal:
        """
        Calculate total realized P&L.

        Returns:
            Total realized P&L.
        """
        return self.total_profit - self.total_loss - self.total_fees

    def calculate_total_value(self) -> Decimal:
        """
        Calculate total portfolio value.

        Returns:
            Total value including balance + positions.
        """
        return self.balance + sum(
            p.current_value if p.current_value else p.cost_basis
            for p in self.positions.values()
        )

    def get_portfolio_metrics(self) -> dict[str, any]:
        """
        Get portfolio metrics and statistics.

        Returns:
            Dictionary with portfolio metrics.
        """
        unrealized_pnl = self.calculate_unrealized_pnl()
        realized_pnl = self.calculate_realized_pnl()
        total_pnl = unrealized_pnl + realized_pnl
        total_value = self.calculate_total_value()

        # Calculate return percentage
        if self.initial_balance > 0:
            return_pct = (total_value - self.initial_balance) / self.initial_balance * 100
        else:
            return_pct = Decimal("0")

        # Win rate
        winning_trades = sum(1 for t in self.trades if t.side == TradeSide.SELL)  # Simplified
        total_trades = len(self.trades)
        win_rate = (winning_trades / total_trades * 100) if total_trades > 0 else Decimal("0")

        return {
            "balance": float(self.balance),
            "initial_balance": float(self.initial_balance),
            "total_value": float(total_value),
            "unrealized_pnl": float(unrealized_pnl),
            "realized_pnl": float(realized_pnl),
            "total_pnl": float(total_pnl),
            "return_pct": float(return_pct),
            "total_profit": float(self.total_profit),
            "total_loss": float(self.total_loss),
            "total_fees": float(self.total_fees),
            "open_positions": len(self.positions),
            "total_trades": total_trades,
            "win_rate": float(win_rate),
        }

    def print_summary(self) -> None:
        """Print a portfolio summary to the log."""
        metrics = self.get_portfolio_metrics()

        logger.info("=" * 50)
        logger.info("PORTFOLIO SUMMARY")
        logger.info("=" * 50)
        logger.info(f"Balance:        ${metrics['balance']:.2f}")
        logger.info(f"Total Value:    ${metrics['total_value']:.2f}")
        logger.info(f"Unrealized P&L: ${metrics['unrealized_pnl']:+.2f}")
        logger.info(f"Realized P&L:   ${metrics['realized_pnl']:+.2f}")
        logger.info(f"Total P&L:      ${metrics['total_pnl']:+.2f}")
        logger.info(f"Return:         {metrics['return_pct']:+.2f}%")
        logger.info(f"Open Positions: {metrics['open_positions']}")
        logger.info(f"Total Trades:   {metrics['total_trades']}")
        logger.info(f"Win Rate:       {metrics['win_rate']:.1f}%")
        logger.info("=" * 50)

    def has_exposure(self, market_id: str) -> bool:
        """Check if portfolio has exposure to a market."""
        return any(p.market_id == market_id for p in self.positions.values())

    def get_exposure_amount(self, market_id: str) -> Decimal:
        """Get total exposure amount for a market."""
        return sum(
            p.cost_basis for p in self.positions.values() if p.market_id == market_id
        )

    def validate_new_trade(
        self,
        market_id: str,
        amount: Decimal,
        max_exposure: Optional[Decimal] = None,
    ) -> tuple[bool, str]:
        """
        Validate if a new trade is within exposure limits.

        Args:
            market_id: Market to trade.
            amount: Trade amount.
            max_exposure: Maximum exposure per market (default: 3x max bet).

        Returns:
            Tuple of (valid, reason).
        """
        current_exposure = self.get_exposure_amount(market_id)

        if max_exposure is None:
            max_exposure = self.settings.max_bet_size * 3

        if current_exposure + amount > max_exposure:
            return False, (
                f"Exposure would be ${current_exposure + amount:.2f}, "
                f"exceeds maximum ${max_exposure:.2f}"
            )

        if self.balance < amount:
            return False, f"Insufficient balance: ${self.balance:.2f} < ${amount:.2f}"

        return True, "Trade validated"

    def liquidate_all(self) -> list[Trade]:
        """
        Liquidate all positions at current market prices.

        Returns:
            List of closing trades.
        """
        closing_trades = []

        for position_id in list(self.positions.keys()):
            # Assume exit at current price (would need market data in practice)
            position = self.positions[position_id]
            exit_price = position.current_price or position.avg_entry_price

            trade = self.close_position(position_id, exit_price)
            if trade:
                closing_trades.append(trade)

        logger.info(f"Liquidated {len(closing_trades)} positions")
        return closing_trades

    def reset(self) -> None:
        """Reset portfolio to initial state."""
        self.positions.clear()
        self.trades.clear()
        self.balance = self.initial_balance
        self.total_profit = Decimal("0")
        self.total_loss = Decimal("0")
        self.total_fees = Decimal("0")

        logger.info("Portfolio reset")


# Global portfolio instance
_portfolio: PortfolioManager | None = None


def get_portfolio() -> PortfolioManager:
    """Get the global portfolio instance."""
    global _portfolio
    if _portfolio is None:
        _portfolio = PortfolioManager()
    return _portfolio
