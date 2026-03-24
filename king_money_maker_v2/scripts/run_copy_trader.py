#!/usr/bin/env python3
"""
Copy trading mode entry point.

Monitors target wallets and mirrors their trades.
"""

import asyncio
import signal
import sys
from datetime import datetime, timezone
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from config import get_settings
from copy_trading.copier import TradeCopier
from copy_trading.monitor import WalletMonitor, WalletActivity
from copy_trading.tracker import WalletTracker
from copy_trading.wallets import WalletManager
from core.executor import TradeExecutor
from core.gamma import GammaClient
from core.models import Position, PositionSide, Trade, TradeSide
from core.portfolio import PortfolioManager
from core.risk import RiskManager
from utils.logger import get_logger
from utils.notifications import notify_trade

logger = get_logger(__name__)


class CopyTradingBot:
    """
    Copy trading bot.

    Features:
    - Monitors target wallets
    - Mirrors trades with configurable sizing
    - Applies risk management
    - Tracks wallet performance
    """

    def __init__(self) -> None:
        """Initialize the copy trading bot."""
        self.settings = get_settings()
        self.logger = logger

        # Core components
        self.portfolio = PortfolioManager()
        self.risk = RiskManager()
        self.executor = TradeExecutor()
        self.gamma_client = GammaClient()

        # Copy trading components
        self.wallet_manager = WalletManager()
        self.wallet_tracker = WalletTracker()
        self.trade_copier = TradeCopier(self.risk, self.portfolio)

        # Monitor (initialized with wallets later)
        self.monitor: WalletMonitor | None = None

        # Control
        self.running = False
        self.shutdown_event = asyncio.Event()

        # Statistics
        self.total_trades_copied = 0
        self.session_start = datetime.now(timezone.utc)

    async def start(self) -> None:
        """Start the copy trading bot."""
        self.running = True

        # Load wallets
        self.wallet_manager.import_from_settings()
        wallets = self.wallet_manager.get_enabled_wallets()

        if not wallets:
            self.logger.warning("No wallets configured for copying!")
            self.logger.info("Add wallets via COPY_WALLETS environment variable")
            return

        wallet_addresses = [w.address for w in wallets]

        self.logger.info(f"{'='*50}")
        self.logger.info(f"King Money Maker v2 - Copy Trading Mode")
        self.logger.info(f"{'='*50}")
        self.logger.info(f"Monitoring {len(wallets)} wallets:")
        for w in wallets:
            self.logger.info(f"  - {w.address} ({w.nickname})")
        self.logger.info(f"{'='*50}")
        self.logger.info(f"Sizing Mode: {self.settings.copy_sizing}")
        self.logger.info(f"Copy Amount: ${self.settings.copy_amount:.2f}")
        self.logger.info(f"Follow Buys: {self.settings.copy_follow_buys}")
        self.logger.info(f"Follow Sells: {self.settings.copy_follow_sells}")
        self.logger.info(f"Max Per Market: ${self.settings.copy_max_per_market:.2f}")
        self.logger.info(f"{'='*50}")

        mode = "DRY RUN" if self.settings.dry_run else "LIVE"
        self.logger.info(f"Mode: {mode}")

        if self.settings.dry_run:
            self.logger.info("⚠️  RUNNING IN DRY RUN MODE - NO REAL TRADES")

        # Initialize monitor
        self.monitor = WalletMonitor(wallet_addresses)

        # Start monitoring
        await self._run_monitoring()

    async def _run_monitoring(self) -> None:
        """Run the monitoring loop."""
        interval = 60  # Check every 60 seconds

        self.logger.info(f"Starting monitoring (interval: {interval}s)")

        try:
            while self.running:
                try:
                    # Scan for activity
                    activities = await self.monitor.scan_for_activity()

                    # Process each activity
                    for activity in activities:
                        await self._process_activity(activity)

                    # Wait for next scan
                    try:
                        await asyncio.wait_for(
                            self.shutdown_event.wait(),
                            timeout=interval,
                        )
                    except asyncio.TimeoutError:
                        pass

                    # Periodic status
                    self._log_status()

                except asyncio.CancelledError:
                    break
                except Exception as e:
                    self.logger.error(f"Error in monitoring loop: {e}")
                    await asyncio.sleep(interval)

        finally:
            await self._shutdown()

    async def _process_activity(self, activity: WalletActivity) -> None:
        """Process a wallet activity."""
        self.logger.info(
            f"Activity from {activity.wallet_address[:10]}: "
            f"{activity.side.value} {activity.size:.4f} @ ${activity.price:.4f}"
        )

        # Get market data
        market = await self.gamma_client.get_market(activity.market_id)
        if not market:
            self.logger.warning(f"Could not fetch market: {activity.market_id}")
            return

        # Create copy signal
        trade_data = {
            "side": activity.side.value,
            "price": activity.price,
            "size": activity.size,
            "value": activity.value,
            "source_wallet": activity.wallet_address,
        }

        signal = self.trade_copier.create_copy_signal(trade_data, market)

        if not signal:
            return

        # Risk check
        can_trade, reason = self.risk.can_trade(signal)
        if not can_trade:
            self.logger.debug(f"Copy trade rejected: {reason}")
            return

        # Execute trade
        try:
            order = await self.executor.execute_signal(signal, market)

            if order and order.is_filled:
                self.total_trades_copied += 1

                # Create trade record
                trade = self.trade_copier.create_trade_record(
                    signal, order, market, activity.wallet_address
                )

                self.portfolio.add_trade(trade)
                self.wallet_tracker.record_trade(trade, activity.wallet_address)

                # Create position
                position = Position(
                    position_id=f"copy_pos_{activity.wallet_address[:8]}_{activity.market_id[:8]}",
                    market_id=market.market_id,
                    market_question=market.question,
                    token_id=signal.token_id,
                    outcome=signal.outcome,
                    side=PositionSide.LONG if signal.side == TradeSide.BUY else PositionSide.SHORT,
                    size=trade.size,
                    avg_entry_price=trade.price,
                    cost_basis=trade.value,
                    strategy="copy_trading",
                )

                self.portfolio.add_position(position)
                self.risk.add_position(position)

                # Notify
                try:
                    await notify_trade({
                        "side": trade.side.value,
                        "size": float(trade.size),
                        "price": float(trade.price),
                        "value": float(trade.value),
                        "market_question": trade.market_question,
                        "is_copy": True,
                        "source": activity.wallet_address[:10],
                    })
                except Exception as e:
                    self.logger.debug(f"Could not send notification: {e}")

        except Exception as e:
            self.logger.error(f"Error executing copy trade: {e}")

    def _log_status(self) -> None:
        """Log periodic status."""
        self.logger.info(
            f"Status: {self.total_trades_copied} trades copied, "
            f"balance: ${self.portfolio.balance:.2f}, "
            f"positions: {len(self.portfolio.positions)}"
        )

    async def _shutdown(self) -> None:
        """Clean shutdown."""
        self.logger.info("Shutting down...")

        # Print summary
        self.portfolio.print_summary()

        # Wallet stats
        summary = self.wallet_tracker.get_summary()
        self.logger.info(f"Wallets tracked: {summary['total_wallets']}")
        self.logger.info(f"Total trades observed: {summary['total_trades']}")

        # Cleanup
        if self.monitor:
            await self.monitor.cleanup()
        await self.gamma_client.close()

        session_duration = datetime.now(timezone.utc) - self.session_start
        self.logger.info(f"Session duration: {session_duration}")
        self.logger.info(f"Trades copied: {self.total_trades_copied}")

    def stop(self) -> None:
        """Stop the bot."""
        self.running = False
        self.shutdown_event.set()


async def main() -> int:
    """Main entry point."""
    bot = CopyTradingBot()

    # Setup signal handlers
    def signal_handler(sig, frame):
        logger.info(f"Received signal {sig}")
        bot.stop()

    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    # Run bot
    await bot.start()

    return 0


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
