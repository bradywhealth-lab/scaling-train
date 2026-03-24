#!/usr/bin/env python3
"""
Wallet performance scanner.

Analyzes wallet performance to identify profitable wallets to copy.
"""

import asyncio
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from config import get_settings
from copy_trading.wallets import WalletManager
from copy_trading.monitor import WalletMonitor
from copy_trading.tracker import WalletTracker
from core.gamma import GammaClient
from utils.logger import get_logger

logger = get_logger(__name__)


class WalletScanner:
    """
    Scans and analyzes wallet performance.

    Features:
    - Fetches recent activity for wallets
    - Calculates performance metrics
    - Identifies top performers
    """

    def __init__(self) -> None:
        """Initialize the wallet scanner."""
        self.settings = get_settings()
        self.logger = logger
        self.gamma_client = GammaClient()
        self.wallet_manager = WalletManager()
        self.wallet_tracker = WalletTracker()

    async def scan_wallets(
        self,
        wallets: list[str],
        days: int = 7,
    ) -> dict[str, Any]:
        """
        Scan wallets for performance analysis.

        Args:
            wallets: List of wallet addresses to analyze.
            days: Number of days to look back.

        Returns:
            Analysis results.
        """
        self.logger.info(f"Scanning {len(wallets)} wallets over {days} days...")

        results = {
            "scan_time": datetime.now(timezone.utc).isoformat(),
            "period_days": days,
            "wallets_analyzed": 0,
            "wallets": [],
        }

        for wallet in wallets:
            try:
                # Add to wallet manager
                self.wallet_manager.add_wallet(wallet, nickname=wallet[:10])

                # Fetch recent activity
                monitor = WalletMonitor([wallet])
                activities = await monitor.scan_for_activity()

                # Analyze activity
                wallet_result = await self._analyze_wallet(wallet, activities)
                results["wallets"].append(wallet_result)
                results["wallets_analyzed"] += 1

                # Record trades in tracker
                for activity in activities:
                    from core.models import Trade, TradeSide

                    trade = Trade(
                        trade_id=f"scan_{wallet[:8]}_{activity.market_id[:8]}",
                        market_id=activity.market_id,
                        market_question=activity.market_question,
                        token_id=activity.token_id,
                        side=activity.side,
                        price=activity.price,
                        size=activity.size,
                        value=activity.value,
                        strategy="unknown",
                        signal="BUY",
                        market_price=activity.price,
                        our_probability=activity.price,
                        edge=Decimal("0"),
                        executed_at=activity.timestamp,
                    )

                    self.wallet_tracker.record_trade(trade, wallet)

                await monitor.cleanup()

            except Exception as e:
                self.logger.warning(f"Error analyzing wallet {wallet}: {e}")

        # Sort by performance
        results["wallets"].sort(
            key=lambda w: w.get("win_rate", 0),
            reverse=True,
        )

        # Print summary
        self._print_summary(results)

        return results

    async def _analyze_wallet(
        self,
        wallet: str,
        activities: list,
    ) -> dict[str, Any]:
        """Analyze a single wallet's performance."""
        trades = len(activities)
        volume = sum(a.value for a in activities)

        # Simple analysis (real analysis would need resolution data)
        buy_trades = sum(1 for a in activities if a.side == "BUY")
        sell_trades = trades - buy_trades

        # Calculate average trade size
        avg_size = volume / trades if trades > 0 else Decimal("0")

        # Get last activity time
        last_active = max((a.timestamp for a in activities), default=None)

        return {
            "address": wallet,
            "trades": trades,
            "volume": float(volume),
            "buy_trades": buy_trades,
            "sell_trades": sell_trades,
            "avg_trade_size": float(avg_size),
            "last_active": last_active.isoformat() if last_active else None,
            "win_rate": 0.0,  # Would need resolution data
        }

    def _print_summary(self, results: dict[str, Any]) -> None:
        """Print analysis summary."""
        print("\n" + "="*60)
        print("WALLET SCAN RESULTS")
        print("="*60)
        print(f"Wallets Analyzed: {results['wallets_analyzed']}")
        print(f"Period: {results['period_days']} days")
        print("="*60)

        if results["wallets"]:
            print("\nTOP PERFORMERS:\n")

            for i, wallet in enumerate(results["wallets"][:10], 1):
                print(f"{i}. {wallet['address']}")
                print(f"   Trades: {wallet['trades']}")
                print(f"   Volume: ${wallet['volume']:.2f}")
                print(f"   Avg Size: ${wallet['avg_trade_size']:.2f}")
                if wallet['last_active']:
                    print(f"   Last Active: {wallet['last_active']}")
                print()

        print("="*60)

    async def close(self) -> None:
        """Clean up."""
        await self.gamma_client.close()


async def main() -> int:
    """Main entry point."""
    scanner = WalletScanner()

    # Get wallets from settings or arguments
    settings = get_settings()
    wallets = settings.copy_wallets

    if not wallets:
        logger.warning("No wallets configured via COPY_WALLETS")
        print("\nUsage: Set COPY_WALLETS in .env or pass as argument")
        return 1

    try:
        results = await scanner.scan_wallets(wallets, days=7)
        return 0
    except Exception as e:
        logger.error(f"Scan failed: {e}")
        return 1
    finally:
        await scanner.close()


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
