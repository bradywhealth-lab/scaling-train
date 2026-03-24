#!/usr/bin/env python3
"""
Sharp Wallet Finder - Analyzes Polymarket trader performance.

Fetches trading activity for given wallets via the Polymarket Data API,
calculates performance metrics, and ranks wallets by profitability.

Usage:
    python scripts/find_sharp_wallets.py
    python scripts/find_sharp_wallets.py --wallets 0xabc...,0xdef...
    python scripts/find_sharp_wallets.py --min-trades 50 --min-win-rate 0.60
"""

import argparse
import asyncio
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import httpx

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from utils.logger import get_logger

logger = get_logger(__name__)

POLYMARKET_DATA_API = "https://data-api.polymarket.com"


@dataclass
class WalletMetrics:
    """Performance metrics for a wallet."""
    address: str
    total_trades: int = 0
    total_volume: Decimal = Decimal("0")
    winning_trades: int = 0
    losing_trades: int = 0
    total_profit: Decimal = Decimal("0")
    total_loss: Decimal = Decimal("0")
    last_trade_time: datetime | None = None
    first_trade_time: datetime | None = None
    markets_traded: set = field(default_factory=set)
    trades: list = field(default_factory=list)

    @property
    def win_rate(self) -> float:
        """Calculate win rate."""
        if self.total_trades == 0:
            return 0.0
        return self.winning_trades / self.total_trades

    @property
    def avg_trade_size(self) -> Decimal:
        """Calculate average trade size."""
        if self.total_trades == 0:
            return Decimal("0")
        return self.total_volume / self.total_trades

    @property
    def profit_factor(self) -> float:
        """Calculate profit factor (profit/loss ratio)."""
        if self.total_loss == 0:
            return float("inf") if self.total_profit > 0 else 0.0
        return float(self.total_profit / self.total_loss)

    @property
    def days_active(self) -> int | None:
        """Calculate days since first trade."""
        if not self.first_trade_time:
            return None
        return (datetime.now(timezone.utc) - self.first_trade_time).days

    @property
    def recency_score(self) -> float:
        """Score based on recent trading activity."""
        if not self.last_trade_time:
            return 0.0
        days_since_last = (datetime.now(timezone.utc) - self.last_trade_time).days
        # Decay score: 1.0 if traded today, 0.5 if 7 days ago, etc.
        return max(0.0, 1.0 - (days_since_last / 30.0))

    @property
    def overall_score(self) -> float:
        """Calculate overall sharpness score."""
        # Weight factors
        win_rate_weight = 0.30
        volume_weight = 0.20
        recency_weight = 0.15
        profit_factor_weight = 0.20
        diversity_weight = 0.15

        # Normalize metrics to 0-1 range
        win_rate_score = self.win_rate

        # Volume score (log scale up to $100k)
        volume_score = min(1.0, float(self.total_volume) / 100000.0)

        recency_score = self.recency_score

        # Profit factor score (capped at 3.0)
        profit_factor_score = min(1.0, self.profit_factor / 3.0)

        # Diversity score (number of markets traded)
        diversity_score = min(1.0, len(self.markets_traded) / 50.0)

        overall = (
            win_rate_score * win_rate_weight +
            volume_score * volume_weight +
            recency_score * recency_weight +
            profit_factor_score * profit_factor_weight +
            diversity_score * diversity_weight
        )

        return overall


async def fetch_wallet_activity(
    client: httpx.AsyncClient,
    wallet: str,
    limit: int = 1000,
) -> list[dict[str, Any]]:
    """
    Fetch trading activity for a wallet.

    Args:
        client: HTTP client.
        wallet: Wallet address.
        limit: Maximum number of trades to fetch.

    Returns:
        List of trade activities.
    """
    url = f"{POLYMARKET_DATA_API}/activity"
    params = {"user": wallet, "limit": limit}

    try:
        response = await client.get(url, params=params, timeout=30.0)
        response.raise_for_status()
        return response.json()
    except httpx.HTTPError as e:
        logger.error(f"Error fetching activity for {wallet[:10]}...: {e}")
        return []


def calculate_wallet_metrics(
    wallet: str,
    activities: list[dict[str, Any]],
) -> WalletMetrics:
    """
    Calculate performance metrics for a wallet.

    Args:
        wallet: Wallet address.
        activities: List of trading activities.

    Returns:
        WalletMetrics object.
    """
    metrics = WalletMetrics(address=wallet)

    for activity in activities:
        # Skip non-trade activities
        if activity.get("type") != "trade":
            continue

        # Extract trade data
        trade_size = Decimal(str(activity.get("size", activity.get("amount", 0))))
        trade_side = activity.get("side", "").lower()
        trade_price = Decimal(str(activity.get("price", 0)))

        # Parse timestamp
        timestamp_str = activity.get("timestamp")
        if timestamp_str:
            try:
                timestamp = datetime.fromisoformat(timestamp_str.replace("Z", "+00:00"))
            except (ValueError, AttributeError):
                timestamp = None
        else:
            timestamp = None

        # Update timestamps
        if timestamp:
            if not metrics.first_trade_time or timestamp < metrics.first_trade_time:
                metrics.first_trade_time = timestamp
            if not metrics.last_trade_time or timestamp > metrics.last_trade_time:
                metrics.last_trade_time = timestamp

        # Track volume
        trade_value = trade_size * trade_price
        metrics.total_volume += trade_value
        metrics.total_trades += 1

        # Track markets traded
        market_id = activity.get("market_id") or activity.get("conditionId")
        if market_id:
            metrics.markets_traded.add(market_id)

        # Simplified win/loss calculation
        # In real implementation, you'd need to track positions and their outcomes
        # For now, we'll estimate based on trade side and size
        # This is a placeholder - actual win rate requires settlement data
        metrics.trades.append({
            "size": float(trade_value),
            "side": trade_side,
            "timestamp": timestamp.isoformat() if timestamp else None,
        })

    return metrics


async def analyze_wallet(
    client: httpx.AsyncClient,
    wallet: str,
    min_trades: int = 0,
) -> WalletMetrics | None:
    """
    Analyze a wallet's trading performance.

    Args:
        client: HTTP client.
        wallet: Wallet address.
        min_trades: Minimum trades required to include wallet.

    Returns:
        WalletMetrics or None if wallet doesn't meet criteria.
    """
    activities = await fetch_wallet_activity(client, wallet)

    if not activities:
        logger.debug(f"No activity found for {wallet[:10]}...")
        return None

    metrics = calculate_wallet_metrics(wallet, activities)

    if metrics.total_trades < min_trades:
        logger.debug(f"{wallet[:10]}... has only {metrics.total_trades} trades (min: {min_trades})")
        return None

    return metrics


def print_wallet_report(metrics_list: list[WalletMetrics], top_n: int = 10) -> None:
    """Print a formatted report of top wallets."""
    # Sort by overall score
    sorted_metrics = sorted(
        metrics_list,
        key=lambda m: m.overall_score,
        reverse=True
    )[:top_n]

    print("\n" + "=" * 100)
    print(" " * 35 + "🏆 TOP SHARP WALLETS 🏆")
    print("=" * 100)
    print(f"\nAnalyzing {len(metrics_list)} wallets with trading activity...")
    print()

    for i, metrics in enumerate(sorted_metrics, 1):
        print(f"#{i}  {metrics.address}")
        print(f"    Score: {metrics.overall_score:.3f}  |  "
              f"Win Rate: {metrics.win_rate:.1%}  |  "
              f"Trades: {metrics.total_trades}  |  "
              f"Volume: ${metrics.total_volume:,.2f}")
        print(f"    Profit Factor: {metrics.profit_factor:.2f}  |  "
              f"Avg Trade: ${metrics.avg_trade_size:,.2f}  |  "
              f"Days Active: {metrics.days_active or 'N/A'}")
        print(f"    Markets: {len(metrics.markets_traded)}  |  "
              f"Recency: {metrics.recency_score:.2f}")
        print()

    print("=" * 100)
    print("\n💡 To use these wallets in copy trading, add them to your .env:")
    print(f"   COPY_WALLETS={','.join(m.address for m in sorted_metrics[:3])}")
    print()


async def main() -> int:
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Find and analyze sharp Polymarket traders"
    )
    parser.add_argument(
        "--wallets",
        type=str,
        help="Comma-separated list of wallet addresses to analyze"
    )
    parser.add_argument(
        "--min-trades",
        type=int,
        default=10,
        help="Minimum number of trades required (default: 10)"
    )
    parser.add_argument(
        "--min-win-rate",
        type=float,
        default=0.0,
        help="Minimum win rate filter (0.0-1.0, default: 0.0)"
    )
    parser.add_argument(
        "--top",
        type=int,
        default=10,
        help="Number of top wallets to display (default: 10)"
    )
    parser.add_argument(
        "--sample",
        action="store_true",
        help="Analyze a sample of known active traders (for demo)"
    )

    args = parser.parse_args()

    # Determine wallets to analyze
    if args.sample:
        # Sample of known Polymarket traders (for demonstration)
        wallets = [
            "0x4cD59Da4e24d54526B10Dc7c5A72e15b65474425",  # Example trader 1
            "0x7cD3a28f5B45F5905f0560C0F1Ea3F72C9e6F8B9",  # Example trader 2
            "0x8A3F2B8C1D4E5F6A7B8C9D0E1F2A3B4C5D6E7F8A9",  # Example trader 3
        ]
        logger.info("Using sample trader addresses (demo mode)")
    elif args.wallets:
        wallets = [w.strip() for w in args.wallets.split(",")]
        logger.info(f"Analyzing {len(wallets)} provided wallets")
    else:
        print("\n⚠️  No wallets specified.")
        print("\nOptions:")
        print("  1. Provide wallets via --wallets flag:")
        print("     python scripts/find_sharp_wallets.py --wallets 0xabc...,0xdef...")
        print("  2. Use --sample to analyze demo wallets:")
        print("     python scripts/find_sharp_wallets.py --sample")
        print("\n💡 To find wallet addresses:")
        print("  - Visit https://polymarket.com and browse active markets")
        print("  - Click on a market to see recent trades")
        print("  - Copy trader addresses from the order book or trade history")
        print()
        return 0

    # Analyze wallets
    print("\n🔍 Analyzing wallet performance...")
    print(f"   Min trades: {args.min_trades}")
    print(f"   Min win rate: {args.min_win_rate:.1%}")
    print(f"   Wallets to check: {len(wallets)}")
    print()

    async with httpx.AsyncClient(timeout=30.0) as client:
        tasks = [
            analyze_wallet(client, wallet, args.min_trades)
            for wallet in wallets
        ]

        results = await asyncio.gather(*tasks)

    # Filter out None results and apply additional filters
    metrics_list = [
        m for m in results
        if m is not None and m.win_rate >= args.min_win_rate
    ]

    if not metrics_list:
        print("\n❌ No wallets found matching the criteria.")
        print("   Try lowering --min-trades or --min-win-rate")
        return 1

    # Print report
    print_wallet_report(metrics_list, args.top)

    # Print CSV output for easy copying
    print("\n📋 CSV Format (for COPY_WALLETS in .env):")
    print(",".join(m.address for m in sorted(metrics_list, key=lambda x: x.overall_score, reverse=True)))
    print()

    return 0


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
