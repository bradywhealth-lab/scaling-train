#!/usr/bin/env python3
"""
Read-only market scanner.

Scans markets and reports opportunities without executing any trades.
Useful for research and testing strategies.
"""

import asyncio
import sys
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from config import get_settings
from core.gamma import GammaClient
from core.models import Market
from strategies import (
    ArbitrageStrategy,
    EVScannerStrategy,
    MeanReversionStrategy,
    TemperatureLadderStrategy,
    WeatherStrategy,
)
from utils.logger import get_logger

logger = get_logger(__name__)


class MarketScanner:
    """
    Read-only market scanner.

    Scans markets using enabled strategies and reports opportunities.
    Does not execute any trades - safe for research and testing.
    """

    def __init__(self) -> None:
        """Initialize the scanner."""
        self.settings = get_settings()
        self.logger = logger
        self.gamma_client = GammaClient()

        # Initialize strategies
        self.strategies = []
        self._initialize_strategies()

    def _initialize_strategies(self) -> None:
        """Initialize enabled strategies."""
        enabled_strategies = self.settings.get_strategy_list()

        strategy_classes = {
            "arbitrage": ArbitrageStrategy,
            "weather": WeatherStrategy,
            "temperature_ladder": TemperatureLadderStrategy,
            "ev_scanner": EVScannerStrategy,
            "mean_reversion": MeanReversionStrategy,
        }

        for strategy_name in enabled_strategies:
            if strategy_name in strategy_classes:
                strategy_class = strategy_classes[strategy_name]
                self.strategies.append(strategy_class())

        self.logger.info(f"Initialized {len(self.strategies)} strategies")

    async def scan(self, limit: int = 100) -> dict[str, Any]:
        """
        Scan markets for opportunities.

        Args:
            limit: Maximum number of markets to scan.

        Returns:
            Scan results with signals found.
        """
        self.logger.info(f"Starting market scan (max {limit} markets)...")

        # Fetch markets
        markets = await self.gamma_client.get_markets(
            limit=limit,
            active=True,
        )

        self.logger.info(f"Fetched {len(markets)} active markets")

        # Run strategies
        all_signals = []

        for strategy in self.strategies:
            self.logger.info(f"Running {strategy.name} strategy...")

            try:
                result = await strategy.generate_signals(markets)

                self.logger.info(
                    f"{strategy.name}: {len(result.signals)} signals, "
                    f"{result.scan_duration_ms:.0f}ms"
                )

                all_signals.extend(result.signals)

            except Exception as e:
                self.logger.error(f"Error in {strategy.name}: {e}")

        # Compile results
        results = {
            "scan_time": datetime.now(timezone.utc).isoformat(),
            "markets_scanned": len(markets),
            "strategies_run": len(self.strategies),
            "total_signals": len(all_signals),
            "signals": [],
        }

        # Format signals
        for signal in all_signals:
            results["signals"].append({
                "strategy": signal.strategy,
                "market": signal.market_question,
                "signal_type": signal.signal_type.value,
                "market_price": float(signal.market_price),
                "our_probability": float(signal.our_probability),
                "edge": float(signal.edge),
                "recommended_size": float(signal.recommended_size) if signal.recommended_size else 0,
                "reasoning": signal.reasoning,
            })

        # Print summary
        self._print_summary(results)

        return results

    def _print_summary(self, results: dict[str, Any]) -> None:
        """Print scan summary."""
        print("\n" + "="*60)
        print("MARKET SCAN RESULTS")
        print("="*60)
        print(f"Markets Scanned: {results['markets_scanned']}")
        print(f"Strategies Run: {results['strategies_run']}")
        print(f"Signals Found: {results['total_signals']}")
        print("="*60)

        if results["signals"]:
            print("\nTOP OPPORTUNITIES:\n")

            # Sort by edge
            sorted_signals = sorted(
                results["signals"],
                key=lambda s: s["edge"],
                reverse=True,
            )[:10]

            for i, signal in enumerate(sorted_signals, 1):
                print(f"{i}. {signal['strategy']}")
                print(f"   Market: {signal['market'][:60]}...")
                print(f"   Action: {signal['signal_type']}")
                print(f"   Price: ${signal['market_price']:.4f}")
                print(f"   Edge: {signal['edge']:.2%}")
                if signal['recommended_size']:
                    print(f"   Size: ${signal['recommended_size']:.2f}")
                print(f"   Reasoning: {signal['reasoning'][:80]}...")
                print()

        print("="*60)

    async def close(self) -> None:
        """Clean up resources."""
        for strategy in self.strategies:
            await strategy.cleanup()
        await self.gamma_client.close()


async def main() -> int:
    """Main entry point."""
    scanner = MarketScanner()

    try:
        results = await scanner.scan(limit=200)
        return 0
    except Exception as e:
        logger.error(f"Scan failed: {e}")
        return 1
    finally:
        await scanner.close()


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
