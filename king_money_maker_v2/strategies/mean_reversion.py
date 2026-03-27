"""
Mean reversion strategy for high-volume markets.

Identifies overreactions in liquid markets and bets on price normalization.
"""

from decimal import Decimal
from typing import Optional

from config import get_settings
from config.constants import OUTCOME_NO, OUTCOME_YES
from core.models import Market, OrderBook, Signal, SignalType, TradeSide
from core.orderbook import OrderBookAnalyzer
from strategies.base import BaseStrategy, StrategyResult
from utils.logger import get_logger

logger = get_logger(__name__)


class MeanReversionStrategy(BaseStrategy):
    """
    Mean reversion strategy for high-volume markets.

    Logic:
    1. Track high-volume markets (liquidity > threshold)
    2. Identify sharp price movements (> threshold)
    3. Check order book for imbalance
    4. Bet on reversion to mean

    Works best on:
    - Political markets with frequent polls
    - High-volume crypto markets
    - Sports with frequent scoring updates
    """

    def __init__(self) -> None:
        """Initialize mean reversion strategy."""
        super().__init__("mean_reversion")
        self.min_liquidity = Decimal("1000")
        self.min_volume_24h = Decimal("10000")
        self.price_movement_threshold = Decimal("0.08")  # 8% movement (lowered from 15% for better signal detection)

    async def generate_signals(
        self,
        markets: list[Market],
    ) -> StrategyResult:
        """
        Scan for mean reversion opportunities.

        Args:
            markets: List of markets to scan.

        Returns:
            StrategyResult with mean reversion signals.
        """
        result = StrategyResult()

        for market in markets:
            if not self.should_trade_market(market):
                continue

            # Filter for high-volume markets
            if market.liquidity < self.min_liquidity:
                continue

            if market.volume_24h < self.min_volume_24h:
                continue

            # Check order books
            if not market.yes_orderbook or not market.no_orderbook:
                continue

            signal = self._check_mean_reversion(market)
            if signal:
                result.add_signal(signal)

        return result

    def _check_mean_reversion(self, market: Market) -> Optional[Signal]:
        """
        Check if a market shows mean reversion potential.

        Args:
            market: Market to analyze.

        Returns:
            Signal or None.
        """
        yes_book = market.yes_orderbook
        no_book = market.no_orderbook

        if not yes_book or not no_book:
            return None

        # Analyze order book depth
        yes_depth = self._calculate_depth(yes_book)
        no_depth = self._calculate_depth(no_book)

        # Calculate order book imbalance
        total_depth = yes_depth + no_depth
        if total_depth == 0:
            return None

        imbalance = (yes_depth - no_depth) / total_depth

        # Get prices
        yes_price = market.best_yes_price or yes_book.mid_price or Decimal("0.5")
        no_price = market.best_no_price or no_book.mid_price or Decimal("0.5")

        # Check for large imbalance (suggests overreaction)
        imbalance_threshold = Decimal("0.3")  # 30% imbalance

        if abs(imbalance) > imbalance_threshold:
            # Determine direction
            if imbalance > 0:
                # Too many YES orders - market may be overbought
                # Consider NO (bet against the crowd)
                our_probability = Decimal("1") - no_price
                outcome = OUTCOME_NO
                side = TradeSide.SELL
                reasoning = (
                    f"Order book imbalance: {imbalance:.1%} more YES depth. "
                    f"Market may be overextended. Betting on reversion."
                )
            else:
                # Too many NO orders - market may be oversold
                # Consider YES
                our_probability = yes_price
                outcome = OUTCOME_YES
                side = TradeSide.BUY
                reasoning = (
                    f"Order book imbalance: {abs(imbalance):.1%} more NO depth. "
                    f"Market may be oversold. Betting on reversion."
                )

            # Calculate edge
            market_price = yes_price if outcome == OUTCOME_YES else no_price
            edge = abs(imbalance) * Decimal("0.5")  # Conservative edge estimate

            # Check minimum edge
            if edge < self.settings.min_edge:
                return None

            # Get token ID
            token_id = market.outcome_tokens.get(outcome, "")
            if not token_id:
                return None

            # Calculate position size (smaller for mean reversion)
            base_size = self.settings.max_bet_size * Decimal("0.5")
            recommended_size = min(base_size, self.settings.bankroll * Decimal("0.05"))

            if recommended_size < Decimal("1.00"):
                return None

            signal = Signal(
                signal_id=f"mean_rev_{market.market_id}",
                strategy=self.name,
                signal_type=SignalType.BUY if side == TradeSide.BUY else SignalType.SELL,
                market_id=market.market_id,
                market_question=market.question,
                market_price=market_price,
                our_probability=our_probability,
                confidence=Decimal("0.6"),  # Lower confidence for mean reversion
                edge=edge,
                kelly_fraction=self.settings.kelly_fraction * Decimal("0.5"),  # Half Kelly
                recommended_size=recommended_size,
                token_id=token_id,
                outcome=outcome,
                side=side,
                reasoning=reasoning,
                metadata={
                    "imbalance": str(imbalance),
                    "yes_depth": str(yes_depth),
                    "no_depth": str(no_depth),
                    "yes_price": str(yes_price),
                    "no_price": str(no_price),
                    "is_mean_reversion": True,
                },
            )

            logger.info(
                f"📈 MEAN REVERSION: {market.question[:50]}... "
                f"| Imbalance: {imbalance:.1%} "
                f"| {outcome} @ {market_price:.4f} "
                f"| Edge: {edge:.2%}"
            )

            return signal

        return None

    def _calculate_depth(self, orderbook: OrderBook, levels: int = 5) -> Decimal:
        """
        Calculate total depth on one side of order book.

        Args:
            orderbook: Order book to analyze.
            levels: Number of levels to include.

        Returns:
            Total depth.
        """
        if orderbook.side == "bids":
            levels_to_sum = orderbook.bids[:levels]
        else:
            levels_to_sum = orderbook.asks[:levels]

        return sum(level.size for level in levels_to_sum)

    def analyze_price_momentum(
        self,
        market: Market,
        periods: int = 24,
    ) -> Optional[Decimal]:
        """
        Analyze price momentum over recent periods.

        This would require historical price data.
        Placeholder for future implementation.

        Args:
            market: Market to analyze.
            periods: Number of periods to look back.

        Returns:
            Momentum score or None.
        """
        # This would fetch price history from Gamma API
        # and calculate momentum indicators
        return None
