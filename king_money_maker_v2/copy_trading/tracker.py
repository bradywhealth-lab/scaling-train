"""
Wallet tracker for analyzing wallet performance.

Tracks trading history, win rates, and profitability of target wallets.
"""

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any, Optional

from config import get_settings
from core.models import Trade, TradeSide
from utils.logger import get_logger

logger = get_logger(__name__)


@dataclass
class WalletStats:
    """Statistics for a tracked wallet."""

    wallet_address: str
    total_trades: int = 0
    winning_trades: int = 0
    losing_trades: int = 0
    total_volume: Decimal = Decimal("0")
    total_pnl: Decimal = Decimal("0")
    win_rate: Decimal = Decimal("0")
    avg_trade_size: Decimal = Decimal("0")
    last_trade_time: Optional[datetime] = None
    last_updated: datetime = field(default_factory=datetime.utcnow)

    def calculate_win_rate(self) -> Decimal:
        """Calculate win rate percentage."""
        if self.total_trades == 0:
            return Decimal("0")
        return Decimal(self.winning_trades) / Decimal(self.total_trades) * 100

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary."""
        return {
            "wallet_address": self.wallet_address,
            "total_trades": self.total_trades,
            "winning_trades": self.winning_trades,
            "losing_trades": self.losing_trades,
            "total_volume": float(self.total_volume),
            "total_pnl": float(self.total_pnl),
            "win_rate": float(self.calculate_win_rate()),
            "avg_trade_size": float(self.avg_trade_size),
            "last_trade_time": self.last_trade_time.isoformat() if self.last_trade_time else None,
            "last_updated": self.last_updated.isoformat(),
        }


class WalletTracker:
    """
    Tracks wallet performance over time.

    Features:
    - Records all trades from tracked wallets
    - Calculates performance statistics
    - Persists data to disk
    - Ranks wallets by profitability
    """

    def __init__(self, data_dir: Optional[Path] = None) -> None:
        """Initialize the wallet tracker."""
        self.settings = get_settings()
        self.data_dir = data_dir or self.settings.data_dir
        self.data_dir.mkdir(parents=True, exist_ok=True)

        self.stats_file = self.data_dir / "wallet_stats.json"
        self.trades_file = self.data_dir / "wallet_trades.json"

        self.wallet_stats: dict[str, WalletStats] = {}
        self.trades: list[dict] = []

        self._load_data()

    def record_trade(self, trade: Trade, source_wallet: str) -> None:
        """
        Record a trade from a tracked wallet.

        Args:
            trade: Trade data.
            source_wallet: Wallet that made the trade.
        """
        wallet_lower = source_wallet.lower()

        # Initialize stats if needed
        if wallet_lower not in self.wallet_stats:
            self.wallet_stats[wallet_lower] = WalletStats(
                wallet_address=wallet_lower,
            )

        stats = self.wallet_stats[wallet_lower]

        # Update stats
        stats.total_trades += 1
        stats.total_volume += trade.value
        stats.last_trade_time = trade.executed_at
        stats.last_updated = datetime.now(timezone.utc)

        # Calculate approximate P&L (simplified - would need resolution data)
        # For copy trading, we track the trade but can't know final P&L until resolution
        # This is a placeholder for actual P&L tracking

        # Update average
        stats.avg_trade_size = stats.total_volume / Decimal(stats.total_trades)

        # Store trade
        trade_record = {
            "trade_id": trade.trade_id,
            "source_wallet": source_wallet,
            "market_id": trade.market_id,
            "market_question": trade.market_question,
            "side": trade.side.value,
            "price": float(trade.price),
            "size": float(trade.size),
            "value": float(trade.value),
            "executed_at": trade.executed_at.isoformat(),
            "transaction_hash": trade.transaction_hash,
        }

        self.trades.append(trade_record)

        self._save_data()

        logger.debug(
            f"Recorded trade from {source_wallet}: {trade.market_question[:40]}... "
            f"{trade.side.value} {trade.size:.4f} @ {trade.price:.4f}"
        )

    def get_wallet_stats(self, wallet: str) -> Optional[WalletStats]:
        """Get statistics for a wallet."""
        return self.wallet_stats.get(wallet.lower())

    def get_top_performers(
        self,
        min_trades: int = 10,
        limit: int = 10,
    ) -> list[WalletStats]:
        """
        Get top performing wallets.

        Args:
            min_trades: Minimum number of trades required.
            limit: Maximum number of wallets to return.

        Returns:
            List of wallet stats sorted by performance.
        """
        qualified = [
            stats for stats in self.wallet_stats.values()
            if stats.total_trades >= min_trades
        ]

        # Sort by win rate, then total volume
        qualified.sort(
            key=lambda s: (s.calculate_win_rate(), s.total_volume),
            reverse=True,
        )

        return qualified[:limit]

    def get_wallet_rank(self, wallet: str) -> Optional[int]:
        """
        Get the rank of a wallet among all tracked wallets.

        Args:
            wallet: Wallet address.

        Returns:
            Rank (1-based) or None if wallet not tracked.
        """
        wallet_lower = wallet.lower()
        if wallet_lower not in self.wallet_stats:
            return None

        sorted_wallets = sorted(
            self.wallet_stats.values(),
            key=lambda s: s.calculate_win_rate(),
            reverse=True,
        )

        for i, stats in enumerate(sorted_wallets, 1):
            if stats.wallet_address == wallet_lower:
                return i

        return None

    def get_wallet_trades(
        self,
        wallet: str,
        limit: int = 100,
    ) -> list[dict]:
        """
        Get recent trades for a wallet.

        Args:
            wallet: Wallet address.
            limit: Maximum number of trades.

        Returns:
            List of trade records.
        """
        wallet_lower = wallet.lower()

        wallet_trades = [
            t for t in self.trades
            if t["source_wallet"].lower() == wallet_lower
        ]

        # Sort by time descending
        wallet_trades.sort(
            key=lambda t: t["executed_at"],
            reverse=True,
        )

        return wallet_trades[:limit]

    def calculate_sharpe_ratio(self, wallet: str) -> Optional[Decimal]:
        """
        Calculate Sharpe ratio for a wallet.

        Args:
            wallet: Wallet address.

        Returns:
            Sharpe ratio or None if insufficient data.
        """
        # This would require trade-by-trade return data
        # Placeholder for now
        stats = self.get_wallet_stats(wallet)
        if not stats or stats.total_trades < 10:
            return None

        # Simplified Sharpe using win rate
        win_rate = stats.calculate_win_rate() / 100
        sharpe = (win_rate - 0.5) / 0.5  # Normalize around 50%
        return Decimal(str(sharpe))

    def get_summary(self) -> dict[str, Any]:
        """Get summary statistics for all tracked wallets."""
        if not self.wallet_stats:
            return {
                "total_wallets": 0,
                "total_trades": 0,
                "total_volume": 0,
            }

        total_trades = sum(s.total_trades for s in self.wallet_stats.values())
        total_volume = sum(s.total_volume for s in self.wallet_stats.values())
        avg_win_rate = sum(
            s.calculate_win_rate() for s in self.wallet_stats.values()
        ) / len(self.wallet_stats)

        return {
            "total_wallets": len(self.wallet_stats),
            "total_trades": total_trades,
            "total_volume": float(total_volume),
            "average_win_rate": float(avg_win_rate),
            "top_performers": [
                {
                    "wallet": s.wallet_address,
                    "trades": s.total_trades,
                    "win_rate": float(s.calculate_win_rate()),
                    "volume": float(s.total_volume),
                }
                for s in self.get_top_performers(limit=5)
            ],
        }

    def _load_data(self) -> None:
        """Load persisted data from disk."""
        # Load stats
        if self.stats_file.exists():
            try:
                with open(self.stats_file) as f:
                    data = json.load(f)
                    for wallet_str, stats_dict in data.items():
                        stats = WalletStats(
                            wallet_address=stats_dict["wallet_address"],
                            total_trades=stats_dict["total_trades"],
                            winning_trades=stats_dict.get("winning_trades", 0),
                            losing_trades=stats_dict.get("losing_trades", 0),
                            total_volume=Decimal(str(stats_dict["total_volume"])),
                            total_pnl=Decimal(str(stats_dict.get("total_pnl", 0))),
                            avg_trade_size=Decimal(str(stats_dict["avg_trade_size"])),
                            last_trade_time=datetime.fromisoformat(stats_dict["last_trade_time"])
                            if stats_dict.get("last_trade_time") else None,
                            last_updated=datetime.fromisoformat(stats_dict["last_updated"]),
                        )
                        self.wallet_stats[wallet_str] = stats
            except Exception as e:
                logger.warning(f"Failed to load wallet stats: {e}")

        # Load trades
        if self.trades_file.exists():
            try:
                with open(self.trades_file) as f:
                    self.trades = json.load(f)
            except Exception as e:
                logger.warning(f"Failed to load trades: {e}")

    def _save_data(self) -> None:
        """Save data to disk."""
        try:
            # Save stats
            stats_data = {
                wallet: stats.to_dict()
                for wallet, stats in self.wallet_stats.items()
            }
            with open(self.stats_file, "w") as f:
                json.dump(stats_data, f, indent=2)

            # Save trades (limit to last 10,000 to avoid huge files)
            trades_to_save = self.trades[-10000:]
            with open(self.trades_file, "w") as f:
                json.dump(trades_to_save, f, indent=2)

        except Exception as e:
            logger.warning(f"Failed to save wallet data: {e}")
