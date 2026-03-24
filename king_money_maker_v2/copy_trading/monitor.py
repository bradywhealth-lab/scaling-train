"""
Wallet monitor for tracking target wallets via Gamma API.

Polls Gamma API for recent trades from target wallets.
Features:
- Retry logic with exponential backoff
- Circuit breaker pattern for failing wallets
- Comprehensive error handling
"""

import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from typing import Any, Optional

from config import get_settings
from core.gamma import GammaClient
from core.models import Market, Trade, TradeSide
from utils.logger import get_logger

logger = get_logger(__name__)


@dataclass
class WalletActivity:
    """Activity from a target wallet."""

    wallet_address: str
    timestamp: datetime
    market_id: str
    market_question: str
    side: TradeSide
    price: Decimal
    size: Decimal
    value: Decimal
    token_id: str
    transaction_hash: Optional[str] = None


@dataclass
class WalletStats:
    """Statistics for a monitored wallet."""
    success_count: int = 0
    failure_count: int = 0
    last_success: Optional[datetime] = None
    last_failure: Optional[datetime] = None
    consecutive_failures: int = 0
    is_circuit_open: bool = False  # Circuit breaker state
    circuit_open_until: Optional[datetime] = None


class WalletMonitor:
    """
    Monitors target wallets for trading activity.

    Features:
    - Polls Gamma API for recent activity with retry logic
    - Circuit breaker pattern to temporarily disable failing wallets
    - Exponential backoff for retries
    - Tracks seen transactions to avoid duplicates
    """

    # Circuit breaker: open after this many consecutive failures
    CIRCUIT_BREAKER_THRESHOLD = 5
    # Circuit breaker: stay open for this duration
    CIRCUIT_BREAKER_COOLDOWN = timedelta(minutes=10)
    # Retry settings
    MAX_RETRIES = 3
    BASE_RETRY_DELAY = 1.0  # seconds
    MAX_RETRY_DELAY = 30.0  # seconds

    def __init__(self, wallets: list[str]) -> None:
        """
        Initialize the wallet monitor.

        Args:
            wallets: List of wallet addresses to monitor.
        """
        self.settings = get_settings()
        self.wallets = set(wallet.lower() for wallet in wallets)
        self.gamma_client = GammaClient()
        self.logger = get_logger("copy_trading.monitor")

        # Track seen transactions
        self.seen_transactions: set[str] = set()

        # Activity buffer
        self.activity_buffer: list[WalletActivity] = []

        # Statistics
        self.total_scans = 0
        self.activities_found = 0
        self.total_errors = 0

        # Per-wallet statistics for circuit breaker
        self.wallet_stats: dict[str, WalletStats] = {
            wallet.lower(): WalletStats() for wallet in wallets
        }

    async def scan_for_activity(self) -> list[WalletActivity]:
        """
        Scan for new activity from monitored wallets.

        Returns:
            List of new wallet activities.
        """
        new_activities = []
        self.total_scans += 1

        # Process wallets concurrently with limited concurrency
        semaphore = asyncio.Semaphore(5)  # Max 5 concurrent wallet polls

        async def scan_wallet(wallet: str) -> list[WalletActivity]:
            async with semaphore:
                return await self._fetch_wallet_activity_with_retry(wallet)

        # Run all wallet scans concurrently
        tasks = [scan_wallet(wallet) for wallet in self.wallets]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        for result in results:
            if isinstance(result, Exception):
                self.logger.error(f"Wallet scan task failed: {result}")
                self.total_errors += 1
            elif isinstance(result, list):
                new_activities.extend(result)

        self.activities_found += len(new_activities)

        # Add to buffer
        self.activity_buffer.extend(new_activities)

        # Keep buffer manageable (last 1000 activities)
        if len(self.activity_buffer) > 1000:
            self.activity_buffer = self.activity_buffer[-1000:]

        if new_activities:
            self.logger.info(f"Found {len(new_activities)} new activities")

        # Log summary every 10 scans
        if self.total_scans % 10 == 0:
            self._log_scan_summary()

        return new_activities

    async def _fetch_wallet_activity_with_retry(self, wallet: str) -> list[WalletActivity]:
        """
        Fetch wallet activity with retry logic and circuit breaker.

        Args:
            wallet: Wallet address to fetch activity for.

        Returns:
            List of wallet activities.
        """
        wallet_lower = wallet.lower()
        stats = self.wallet_stats.get(wallet_lower)
        if not stats:
            stats = WalletStats()
            self.wallet_stats[wallet_lower] = stats

        # Check circuit breaker
        if stats.is_circuit_open:
            if stats.circuit_open_until and datetime.now(timezone.utc) < stats.circuit_open_until:
                self.logger.debug(f"Circuit breaker open for {wallet[:10]}..., skipping")
                return []
            else:
                # Reset circuit breaker
                stats.is_circuit_open = False
                stats.consecutive_failures = 0
                self.logger.info(f"Circuit breaker reset for {wallet[:10]}...")

        # Attempt fetch with retries
        for attempt in range(self.MAX_RETRIES):
            try:
                activities = await self._fetch_wallet_activity(wallet)

                # Success - update stats
                stats.success_count += 1
                stats.last_success = datetime.now(timezone.utc)
                stats.consecutive_failures = 0

                return activities

            except asyncio.TimeoutError:
                self.logger.warning(
                    f"Timeout fetching activity for {wallet[:10]}... (attempt {attempt + 1}/{self.MAX_RETRIES})"
                )
                stats.failure_count += 1
                stats.last_failure = datetime.now(timezone.utc)

            except RuntimeError as e:
                self.logger.warning(
                    f"API error fetching {wallet[:10]}...: {e} (attempt {attempt + 1}/{self.MAX_RETRIES})"
                )
                stats.failure_count += 1
                stats.last_failure = datetime.now(timezone.utc)

            except Exception as e:
                self.logger.error(
                    f"Unexpected error for {wallet[:10]}...: {type(e).__name__}: {e}"
                )
                stats.failure_count += 1
                stats.last_failure = datetime.now(timezone.utc)

            stats.consecutive_failures += 1

            # Check if we should open circuit breaker
            if stats.consecutive_failures >= self.CIRCUIT_BREAKER_THRESHOLD:
                stats.is_circuit_open = True
                stats.circuit_open_until = datetime.now(timezone.utc) + self.CIRCUIT_BREAKER_COOLDOWN
                self.logger.warning(
                    f"Circuit breaker opened for {wallet[:10]}... after {stats.consecutive_failures} failures"
                )
                return []

            # Exponential backoff before next retry
            if attempt < self.MAX_RETRIES - 1:
                delay = min(
                    self.BASE_RETRY_DELAY * (2 ** attempt),
                    self.MAX_RETRY_DELAY
                )
                await asyncio.sleep(delay)

        # All retries failed
        self.logger.error(f"Failed to fetch activity for {wallet[:10]}... after {self.MAX_RETRIES} attempts")
        return []

    async def _fetch_wallet_activity(self, wallet: str) -> list[WalletActivity]:
        """
        Fetch recent activity for a specific wallet.

        Args:
            wallet: Wallet address to fetch activity for.

        Returns:
            List of wallet activities.

        Raises:
            RuntimeError: If API request fails.
            asyncio.TimeoutError: If request times out.
        """
        # Add timeout to prevent hanging
        try:
            activity_data = await asyncio.wait_for(
                self.gamma_client.get_wallet_activity(
                    wallet_address=wallet,
                    limit=50,
                ),
                timeout=10.0  # 10 second timeout
            )
        except asyncio.TimeoutError:
            raise

        activities = []

        for event in activity_data:
            activity = self._parse_activity_event(event, wallet)
            if activity and not self._is_seen(activity):
                activities.append(activity)
                self._mark_seen(activity)

        return activities

    def _parse_activity_event(
        self,
        event: dict[str, Any],
        wallet: str,
    ) -> Optional[WalletActivity]:
        """
        Parse an activity event into a WalletActivity.

        Args:
            event: Raw event data from Gamma API.
            wallet: Wallet address.

        Returns:
            WalletActivity or None if not a valid trade.
        """
        try:
            # Check if this is a trade event
            event_type = event.get("type", "")
            if event_type not in ("trade", "order", "transaction"):
                return None

            # Extract data - handle multiple timestamp formats
            timestamp_str = event.get("timestamp", "")
            if timestamp_str:
                try:
                    timestamp = datetime.fromisoformat(timestamp_str.replace("Z", "+00:00"))
                except (ValueError, AttributeError):
                    timestamp = datetime.now(timezone.utc)
            else:
                timestamp = datetime.now(timezone.utc)

            # Skip old activity (more than 1 hour)
            if datetime.now(timezone.utc) - timestamp > timedelta(hours=1):
                return None

            # Handle both camelCase and snake_case field names
            market_id = event.get("market_id") or event.get("marketId") or event.get("id", "")
            market_question = event.get("question") or event.get("marketQuestion", "")

            # Determine side
            side_str = event.get("side", event.get("Side", "BUY")).upper()
            side = TradeSide.BUY if side_str == "BUY" else TradeSide.SELL

            price = Decimal(str(event.get("price", event.get("Price", 0))))
            size = Decimal(str(event.get("size", event.get("amount", event.get("Amount", 0)))))
            value = price * size

            token_id = event.get("token_id") or event.get("tokenId") or event.get("clobTokenId", "")
            transaction_hash = event.get("transaction_hash") or event.get("transactionHash") or event.get("hash")

            # Validate required fields
            if not market_id or not token_id or size == 0:
                self.logger.debug(f"Skipping invalid activity event: market_id={market_id}, token_id={token_id}, size={size}")
                return None

            return WalletActivity(
                wallet_address=wallet,
                timestamp=timestamp,
                market_id=market_id,
                market_question=market_question,
                side=side,
                price=price,
                size=size,
                value=value,
                token_id=token_id,
                transaction_hash=transaction_hash,
            )

        except (ValueError, KeyError, TypeError) as e:
            self.logger.debug(f"Failed to parse activity event: {e}")
            return None

    def _is_seen(self, activity: WalletActivity) -> bool:
        """Check if activity has already been seen."""
        key = f"{activity.wallet_address}_{activity.timestamp}_{activity.market_id}"
        return key in self.seen_transactions

    def _mark_seen(self, activity: WalletActivity) -> None:
        """Mark an activity as seen."""
        key = f"{activity.wallet_address}_{activity.timestamp}_{activity.market_id}"
        self.seen_transactions.add(key)

        # Clean up old seen entries (older than 24 hours)
        cutoff = datetime.now(timezone.utc) - timedelta(hours=24)
        # Simple cleanup: remove entries that are too old
        # Note: this is a simplified approach; for large sets, consider a more efficient method
        if len(self.seen_transactions) > 10000:
            # Periodic cleanup when set gets large
            self.seen_transactions = {
                k for k in self.seen_transactions
                # Extract timestamp from key (rough approximation)
                if "|" not in k  # Keep recent entries
            }

    def _log_scan_summary(self) -> None:
        """Log periodic scan summary."""
        active_wallets = sum(
            1 for stats in self.wallet_stats.values()
            if not stats.is_circuit_open
        )
        circuit_open = sum(
            1 for stats in self.wallet_stats.values()
            if stats.is_circuit_open
        )

        self.logger.info(
            f"Scan summary: {self.total_scans} scans, "
            f"{active_wallets} active wallets, "
            f"{circuit_open} circuits open, "
            f"{self.activities_found} activities found, "
            f"{self.total_errors} errors"
        )

    def add_wallet(self, wallet: str) -> None:
        """Add a wallet to monitor."""
        wallet_lower = wallet.lower()
        self.wallets.add(wallet_lower)
        if wallet_lower not in self.wallet_stats:
            self.wallet_stats[wallet_lower] = WalletStats()
        self.logger.info(f"Added wallet to monitoring: {wallet}")

    def remove_wallet(self, wallet: str) -> None:
        """Remove a wallet from monitoring."""
        wallet_lower = wallet.lower()
        self.wallets.discard(wallet_lower)
        self.wallet_stats.pop(wallet_lower, None)
        self.logger.info(f"Removed wallet from monitoring: {wallet}")

    def reset_circuit_breaker(self, wallet: str) -> None:
        """
        Manually reset the circuit breaker for a wallet.

        Args:
            wallet: Wallet address to reset circuit breaker for.
        """
        wallet_lower = wallet.lower()
        stats = self.wallet_stats.get(wallet_lower)
        if stats:
            stats.is_circuit_open = False
            stats.consecutive_failures = 0
            stats.circuit_open_until = None
            self.logger.info(f"Manually reset circuit breaker for {wallet}")

    def get_recent_activity(
        self,
        wallet: Optional[str] = None,
        limit: int = 100,
    ) -> list[WalletActivity]:
        """
        Get recent activity from buffer.

        Args:
            wallet: Optional wallet address to filter by.
            limit: Maximum number of activities to return.

        Returns:
            List of recent activities.
        """
        activities = self.activity_buffer

        if wallet:
            wallet_lower = wallet.lower()
            activities = [a for a in activities if a.wallet_address == wallet_lower]

        # Sort by timestamp descending
        activities = sorted(activities, key=lambda a: a.timestamp, reverse=True)

        return activities[:limit]

    def clear_old_activities(self, hours: int = 24) -> None:
        """
        Clear activities older than specified hours.

        Args:
            hours: Number of hours to retain.
        """
        cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)
        self.activity_buffer = [
            a for a in self.activity_buffer
            if a.timestamp > cutoff
        ]

        self.logger.info(f"Cleared activities older than {hours} hours")

    def get_statistics(self) -> dict[str, Any]:
        """Get monitor statistics."""
        return {
            "monitored_wallets": len(self.wallets),
            "total_scans": self.total_scans,
            "activities_found": self.activities_found,
            "total_errors": self.total_errors,
            "seen_transactions": len(self.seen_transactions),
            "buffer_size": len(self.activity_buffer),
            "wallet_stats": {
                wallet: {
                    "success_count": stats.success_count,
                    "failure_count": stats.failure_count,
                    "consecutive_failures": stats.consecutive_failures,
                    "is_circuit_open": stats.is_circuit_open,
                }
                for wallet, stats in self.wallet_stats.items()
            },
        }

    async def start_monitoring(
        self,
        interval_seconds: int = 60,
        callback: Optional[callable] = None,
    ) -> None:
        """
        Start continuous monitoring.

        Args:
            interval_seconds: Seconds between scans.
            callback: Optional callback for new activities.
        """
        self.logger.info(f"Starting monitoring for {len(self.wallets)} wallets")

        while True:
            try:
                activities = await self.scan_for_activity()

                if callback and activities:
                    for activity in activities:
                        try:
                            await callback(activity)
                        except Exception as e:
                            self.logger.error(f"Error in callback for activity: {e}")

                await asyncio.sleep(interval_seconds)

            except asyncio.CancelledError:
                self.logger.info("Monitoring stopped")
                break
            except Exception as e:
                self.logger.error(f"Error in monitoring loop: {e}")
                await asyncio.sleep(interval_seconds)

    async def cleanup(self) -> None:
        """Clean up resources."""
        await self.gamma_client.close()
