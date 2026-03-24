"""
Base strategy class for all trading strategies.

All strategies should inherit from BaseStrategy and implement
the generate_signals method.
"""

import asyncio
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Optional
import uuid

from config import get_settings
from core.models import Market, Signal, SignalType, TradeSide
from core.gamma import GammaClient
from utils.kelly import calculate_kelly_fraction
from utils.logger import get_logger

logger = get_logger(__name__)


@dataclass
class StrategyResult:
    """Result from a strategy scan."""

    signals: list[Signal] = field(default_factory=list)
    markets_analyzed: int = 0
    opportunities_found: int = 0
    scan_duration_ms: float = 0
    metadata: dict[str, Any] = field(default_factory=dict)

    def add_signal(self, signal: Signal) -> None:
        """Add a signal to the result."""
        self.signals.append(signal)
        self.opportunities_found += 1


class BaseStrategy(ABC):
    """
    Abstract base class for trading strategies.

    All strategies must:
    1. Implement generate_signals() to find trading opportunities
    2. Call the parent __init__ to set up logging and settings
    3. Follow risk management guidelines
    """

    def __init__(self, name: str) -> None:
        """
        Initialize the base strategy.

        Args:
            name: Strategy name (used for logging and signal tracking).
        """
        self.name = name
        self.settings = get_settings()
        self.logger = get_logger(f"strategy.{name}")
        self.gamma_client = GammaClient()

        # Statistics
        self.total_scans = 0
        self.total_signals = 0
        self.last_scan_time: Optional[datetime] = None

    @abstractmethod
    async def generate_signals(
        self,
        markets: list[Market],
    ) -> StrategyResult:
        """
        Generate trading signals from a list of markets.

        Args:
            markets: List of markets to analyze.

        Returns:
            StrategyResult containing any signals found.
        """
        pass

    async def scan(self) -> StrategyResult:
        """
        Perform a full market scan and generate signals.

        This is the main entry point for strategy execution.
        It fetches markets and calls generate_signals().

        Returns:
            StrategyResult with signals from the scan.
        """
        start_time = asyncio.get_event_loop().time()

        try:
            # Fetch markets
            markets = await self._fetch_markets()

            self.logger.info(f"Scanning {len(markets)} markets with {self.name} strategy")

            # Generate signals
            result = await self.generate_signals(markets)

            # Update statistics
            self.total_scans += 1
            self.total_signals += len(result.signals)
            self.last_scan_time = datetime.now(timezone.utc)

            # Record scan duration
            end_time = asyncio.get_event_loop().time()
            result.scan_duration_ms = (end_time - start_time) * 1000
            result.markets_analyzed = len(markets)

            self.logger.info(
                f"Scan complete: {result.markets_analyzed} markets, "
                f"{result.opportunities_found} signals "
                f"({result.scan_duration_ms:.0f}ms)"
            )

            return result

        except Exception as e:
            self.logger.error(f"Error during {self.name} scan: {e}")
            return StrategyResult(markets_analyzed=0)

    async def _fetch_markets(self) -> list[Market]:
        """
        Fetch markets from Gamma API.

        Returns:
            List of active markets.
        """
        try:
            markets = await self.gamma_client.get_markets(
                limit=100,
                active=True,
            )
            return markets
        except Exception as e:
            self.logger.error(f"Failed to fetch markets: {e}")
            return []

    def create_signal(
        self,
        market: Market,
        signal_type: SignalType,
        our_probability: Decimal,
        token_id: str,
        outcome: str,
        reasoning: str,
        confidence: Decimal = Decimal("0.5"),
    ) -> Optional[Signal]:
        """
        Create a trading signal with proper sizing.

        Args:
            market: Target market.
            signal_type: Type of signal (BUY/SELL).
            our_probability: Our estimated probability.
            token_id: Token ID to trade.
            outcome: Outcome name.
            reasoning: Explanation of the signal.
            confidence: Confidence in our estimate (0-1).

        Returns:
            Signal object or None if validation fails.
        """
        # Get market price
        if signal_type == SignalType.BUY:
            market_price = market.best_yes_price or Decimal("0.5")
            side = TradeSide.BUY
        else:
            market_price = market.best_no_price or Decimal("0.5")
            side = TradeSide.SELL

        # Calculate edge
        edge = our_probability - market_price

        # Skip if no edge
        if edge <= self.settings.min_edge:
            return None

        # Calculate position size using Kelly
        kelly_size = calculate_kelly_fraction(
            our_probability,
            market_price,
            self.settings.kelly_fraction,
            self.settings.bankroll,
        )

        # Apply max bet size limit
        recommended_size = min(kelly_size, self.settings.max_bet_size)

        # Minimum size check
        if recommended_size < Decimal("1.00"):
            return None

        # Create signal
        signal = Signal(
            signal_id=str(uuid.uuid4()),
            strategy=self.name,
            signal_type=signal_type,
            market_id=market.market_id,
            market_question=market.question,
            market_price=market_price,
            our_probability=our_probability,
            confidence=confidence,
            edge=edge,
            kelly_fraction=self.settings.kelly_fraction,
            recommended_size=recommended_size,
            token_id=token_id,
            outcome=outcome,
            side=side,
            reasoning=reasoning,
        )

        self.logger.info(
            f"Signal created: {signal_type.value} {market.question[:50]}... "
            f"@ {market_price:.4f} (edge: {edge:.2%})"
        )

        return signal

    def should_trade_market(self, market: Market) -> bool:
        """
        Check if a market is suitable for trading.

        Args:
            market: Market to check.

        Returns:
            True if market should be traded.
        """
        # Skip closed markets
        if not market.is_open:
            return False

        # Skip very low liquidity markets
        if market.liquidity < Decimal("100"):
            return False

        # Skip markets ending very soon (less than 1 hour)
        if market.time_remaining and market.time_remaining < 3600:
            return False

        return True

    def get_statistics(self) -> dict[str, Any]:
        """
        Get strategy statistics.

        Returns:
            Dictionary with strategy stats.
        """
        return {
            "name": self.name,
            "total_scans": self.total_scans,
            "total_signals": self.total_signals,
            "last_scan_time": self.last_scan_time.isoformat() if self.last_scan_time else None,
        }

    async def cleanup(self) -> None:
        """Clean up resources when stopping the strategy."""
        await self.gamma_client.close()


class SimpleStrategy(BaseStrategy):
    """
    Simple example strategy for testing.

    Looks for markets with large price movements and generates mean-reversion signals.
    """

    async def generate_signals(
        self,
        markets: list[Market],
    ) -> StrategyResult:
        """Generate signals from price anomalies."""
        result = StrategyResult()

        for market in markets:
            if not self.should_trade_market(market):
                continue

            # Simple logic: if YES price > 0.75, consider SELL
            # if YES price < 0.25, consider BUY
            if market.best_yes_price:
                if market.best_yes_price > Decimal("0.75"):
                    # Potential overreaction - consider NO
                    signal = self.create_signal(
                        market=market,
                        signal_type=SignalType.BUY,
                        our_probability=Decimal("1") - market.best_yes_price,
                        token_id=list(market.outcome_tokens.values())[0]
                        if market.outcome_tokens else "",
                        outcome="No",
                        reasoning="Price appears overextended, potential mean reversion",
                    )
                    if signal:
                        result.add_signal(signal)

                elif market.best_yes_price < Decimal("0.25"):
                    # Potential underreaction - consider YES
                    signal = self.create_signal(
                        market=market,
                        signal_type=SignalType.BUY,
                        our_probability=Decimal("1") - market.best_yes_price,
                        token_id=list(market.outcome_tokens.values())[0]
                        if market.outcome_tokens else "",
                        outcome="Yes",
                        reasoning="Price appears depressed, potential mean reversion",
                    )
                    if signal:
                        result.add_signal(signal)

        return result
