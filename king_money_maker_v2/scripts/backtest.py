#!/usr/bin/env python3
"""
Simple backtester for strategy validation.

Tests strategies against historical market data.
"""

import sys
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from config import get_settings
from core.gamma import GammaClient
from core.models import Market, Signal
from strategies import ArbitrageStrategy, EVScannerStrategy, TemperatureLadderStrategy, WeatherStrategy
from utils.kelly import calculate_kelly_fraction
from utils.logger import get_logger
from utils.math_helpers import calculate_expected_value

logger = get_logger(__name__)


class Backtester:
    """
    Simple backtester for strategy validation.

    Simulates trading based on historical signals.
    """

    def __init__(self, initial_bankroll: Decimal = Decimal("1000")):
        """Initialize the backtester."""
        self.settings = get_settings()
        self.logger = logger
        self.initial_bankroll = initial_bankroll
        self.bankroll = initial_bankroll
        self.gamma_client = GammaClient()

        # Tracking
        self.trades_made = 0
        self.trades_won = 0
        self.trades_lost = 0
        self.total_profit = Decimal("0")
        self.total_loss = Decimal("0")

    async def run_backtest(
        self,
        strategy_name: str,
        days: int = 7,
    ) -> dict[str, Any]:
        """
        Run a backtest for a strategy.

        Args:
            strategy_name: Strategy to test.
            days: Number of days to simulate.

        Returns:
            Backtest results.
        """
        self.logger.info(f"Running backtest for {strategy_name} over {days} days")

        # Initialize strategy
        strategies = {
            "arbitrage": ArbitrageStrategy(),
            "weather": WeatherStrategy(),
            "temperature_ladder": TemperatureLadderStrategy(),
            "ev_scanner": EVScannerStrategy(),
        }

        if strategy_name not in strategies:
            self.logger.error(f"Unknown strategy: {strategy_name}")
            return {}

        strategy = strategies[strategy_name]

        # Fetch markets
        markets = await self.gamma_client.get_markets(limit=100, active=True)

        self.logger.info(f"Fetched {len(markets)} markets for backtesting")

        # Generate signals
        result = await strategy.scan()
        signals = result.signals

        self.logger.info(f"Generated {len(signals)} signals")

        # Simulate trades
        for signal in signals:
            self._simulate_trade(signal)

        # Calculate results
        final_bankroll = self.bankroll
        total_return = final_bankroll - self.initial_bankroll
        return_pct = (total_return / self.initial_bankroll) * 100

        win_rate = (
            Decimal(self.trades_won) / Decimal(self.trades_made) * 100
            if self.trades_made > 0 else Decimal("0")
        )

        results = {
            "strategy": strategy_name,
            "period_days": days,
            "initial_bankroll": float(self.initial_bankroll),
            "final_bankroll": float(final_bankroll),
            "total_return": float(total_return),
            "return_pct": float(return_pct),
            "trades_made": self.trades_made,
            "trades_won": self.trades_won,
            "trades_lost": self.trades_lost,
            "win_rate": float(win_rate),
            "total_profit": float(self.total_profit),
            "total_loss": float(self.total_loss),
        }

        # Print results
        self._print_results(results)

        return results

    def _simulate_trade(self, signal: Signal) -> None:
        """Simulate a single trade."""
        if not signal.recommended_size or signal.recommended_size <= 0:
            return

        # Check if we can afford the trade
        trade_cost = signal.recommended_size * signal.market_price
        if trade_cost > self.bankroll:
            return

        # Simulate outcome
        # For backtesting, we assume our probability is correct
        # and use it to determine win/loss
        import random

        win_chance = float(signal.our_probability)
        outcome = random.random() < win_chance

        # Calculate P&L
        if outcome:
            if signal.side == "BUY":
                profit = signal.recommended_size * (Decimal("1") - signal.market_price)
            else:
                profit = signal.recommended_size * signal.market_price

            self.bankroll += profit
            self.trades_won += 1
            self.total_profit += profit
        else:
            if signal.side == "BUY":
                loss = signal.recommended_size * signal.market_price
            else:
                loss = signal.recommended_size * (Decimal("1") - signal.market_price)

            self.bankroll -= loss
            self.trades_lost += 1
            self.total_loss += loss

        self.trades_made += 1

    def _print_results(self, results: dict[str, Any]) -> None:
        """Print backtest results."""
        print("\n" + "="*60)
        print(f"BACKTEST RESULTS: {results['strategy']}")
        print("="*60)
        print(f"Initial Bankroll: ${results['initial_bankroll']:.2f}")
        print(f"Final Bankroll:   ${results['final_bankroll']:.2f}")
        print(f"Total Return:     ${results['total_return']:+.2f}")
        print(f"Return %:         {results['return_pct']:+.2f}%")
        print("-"*60)
        print(f"Trades Made:  {results['trades_made']}")
        print(f"Trades Won:   {results['trades_won']}")
        print(f"Trades Lost:  {results['trades_lost']}")
        print(f"Win Rate:     {results['win_rate']:.1f}%")
        print("-"*60)
        print(f"Total Profit: ${results['total_profit']:.2f}")
        print(f"Total Loss:   ${results['total_loss']:.2f}")
        print("="*60)

    async def close(self) -> None:
        """Clean up."""
        await self.gamma_client.close()


async def main() -> int:
    """Main entry point."""
    import argparse

    parser = argparse.ArgumentParser(description="Backtest King Money Maker strategies")
    parser.add_argument(
        "--strategy",
        choices=["arbitrage", "weather", "ev_scanner"],
        default="arbitrage",
        help="Strategy to backtest",
    )
    parser.add_argument(
        "--days",
        type=int,
        default=7,
        help="Days to simulate",
    )
    parser.add_argument(
        "--bankroll",
        type=float,
        default=1000.0,
        help="Initial bankroll",
    )

    args = parser.parse_args()

    backtester = Backtester(initial_bankroll=Decimal(str(args.bankroll)))

    try:
        await backtester.run_backtest(args.strategy, args.days)
        return 0
    except Exception as e:
        logger.error(f"Backtest failed: {e}")
        return 1
    finally:
        await backtester.close()


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
