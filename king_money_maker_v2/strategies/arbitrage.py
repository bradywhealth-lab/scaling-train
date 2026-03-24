"""
Arbitrage strategy for Polymarket.

Scans for guaranteed profit opportunities where YES + NO prices < $1.00.
"""

from decimal import Decimal
from typing import Optional

from config import get_settings
from config.constants import OUTCOME_NO, OUTCOME_YES
from core.gamma import GammaClient
from core.models import Market, Signal, SignalType, TradeSide
from strategies.base import BaseStrategy, StrategyResult
from utils.logger import get_logger

logger = get_logger(__name__)


class ArbitrageStrategy(BaseStrategy):
    """
    Arbitrage strategy for risk-free profit opportunities.

    Identifies markets where:
    YES price + NO price < $1.00

    This represents a guaranteed profit by buying both outcomes.
    Must account for gas fees (~$0.001 on Polygon) and slippage.
    """

    def __init__(self) -> None:
        """Initialize the arbitrage strategy."""
        super().__init__("arbitrage")
        self.min_profit_threshold = Decimal("0.02")  # Minimum 2 cent profit

    async def generate_signals(
        self,
        markets: list[Market],
    ) -> StrategyResult:
        """
        Scan for arbitrage opportunities.

        Args:
            markets: List of markets to scan.

        Returns:
            StrategyResult with arbitrage signals.
        """
        result = StrategyResult()

        for market in markets:
            if not market.is_binary:
                continue

            if not market.is_open:
                continue

            signal = self._check_arbitrage_opportunity(market)
            if signal:
                result.add_signal(signal)

        return result

    def _check_arbitrage_opportunity(self, market: Market) -> Optional[Signal]:
        """
        Check if a market has an arbitrage opportunity.

        Args:
            market: Market to check.

        Returns:
            Signal if arbitrage exists, None otherwise.
        """
        # Get both prices
        yes_price = market.best_yes_price
        no_price = market.best_no_price

        if yes_price is None or no_price is None:
            return None

        # Calculate combined price
        combined_price = yes_price + no_price

        # Check for arbitrage: combined price < 1.00
        profit = Decimal("1.00") - combined_price

        # Must exceed minimum profit threshold
        if profit <= self.min_profit_threshold:
            return None

        # Calculate optimal sizing
        # For arbitrage, we buy equal amounts of both sides
        # Profit per unit = 1 - (yes_price + no_price)
        profit_per_unit = profit

        # Calculate position size based on bankroll and profit
        # Want to maximize profit while staying within risk limits
        max_size = self.settings.max_bet_size / yes_price
        arb_size = min(max_size, self.settings.bankroll * Decimal("0.5"))

        # Check if profitable after gas (~$0.001 per trade, 2 trades)
        gas_cost = Decimal("0.002")
        net_profit = (arb_size * profit_per_unit) - gas_cost

        if net_profit <= 0:
            return None

        # Get token IDs
        yes_token = market.outcome_tokens.get(OUTCOME_YES, "")
        no_token = market.outcome_tokens.get(OUTCOME_NO, "")

        if not yes_token or not no_token:
            return None

        # Our probability is 100% for arbitrage (guaranteed)
        our_probability = Decimal("1.0")
        edge = profit

        # Create signal
        # We'll create a signal for the YES side (the primary trade)
        signal = Signal(
            signal_id=f"arb_{market.market_id}",
            strategy=self.name,
            signal_type=SignalType.BUY,
            market_id=market.market_id,
            market_question=market.question,
            market_price=yes_price,
            our_probability=our_probability,
            confidence=Decimal("1.0"),
            edge=edge,
            kelly_fraction=Decimal("1.0"),  # Full Kelly for guaranteed profit
            recommended_size=arb_size,
            token_id=yes_token,
            outcome=OUTCOME_YES,
            side=TradeSide.BUY,
            reasoning=(
                f"Arbitrage: YES=${yes_price:.4f} + NO=${no_price:.4f} = ${combined_price:.4f} "
                f"(profit: ${profit:.4f}/unit, ${net_profit:.2f} total)"
            ),
            metadata={
                "yes_token": yes_token,
                "no_token": no_token,
                "yes_price": str(yes_price),
                "no_price": str(no_price),
                "combined_price": str(combined_price),
                "profit_per_unit": str(profit),
                "net_profit": str(net_profit),
                "is_arbitrage": True,
                "requires_hedge": True,
                "hedge_token": no_token,
                "hedge_size": str(arb_size),
            },
        )

        self.logger.info(
            f"✨ ARBITRAGE: {market.question[:60]}... "
            f"| YES=${yes_price:.4f} NO=${no_price:.4f} "
            f"| Profit: ${net_profit:.2f}"
        )

        return signal

    def calculate_arbitrage_return(
        self,
        yes_price: Decimal,
        no_price: Decimal,
        position_size: Decimal,
    ) -> tuple[Decimal, Decimal]:
        """
        Calculate arbitrage return percentage.

        Args:
            yes_price: YES token price.
            no_price: NO token price.
            position_size: Size of each side in tokens.

        Returns:
            Tuple of (profit, return_percentage).
        """
        combined_cost = (yes_price + no_price) * position_size
        profit = position_size - combined_cost
        return_pct = (profit / combined_cost) * 100 if combined_cost > 0 else Decimal("0")

        return profit, return_pct

    def validate_arbitrage_execution(
        self,
        market: Market,
        size: Decimal,
    ) -> tuple[bool, str]:
        """
        Validate if an arbitrage trade can be executed.

        Args:
            market: Target market.
            size: Position size per side.

        Returns:
            Tuple of (valid, reason).
        """
        yes_price = market.best_yes_price
        no_price = market.best_no_price

        if yes_price is None or no_price is None:
            return False, "Missing price data"

        combined_price = yes_price + no_price
        profit = Decimal("1") - combined_price

        if profit <= self.min_profit_threshold:
            return False, f"Profit ${profit:.4f} below threshold ${self.min_profit_threshold}"

        # Check liquidity
        if market.yes_orderbook and market.no_orderbook:
            yes_liquidity = sum(level.size for level in market.yes_orderbook.asks[:5])
            no_liquidity = sum(level.size for level in market.no_orderbook.asks[:5])

            if yes_liquidity < size or no_liquidity < size:
                return False, f"Insufficient liquidity (YES: {yes_liquidity:.2f}, NO: {no_liquidity:.2f})"

        return True, "Arbitrage validated"
