#!/usr/bin/env python3
"""
Autonomous trading mode entry point.

Runs the bot in autonomous mode, scanning markets and executing trades automatically.
"""

import asyncio
import signal
import sys
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from config import get_settings
from config.constants import (
    STRATEGY_ARBITRAGE,
    STRATEGY_EV_SCANNER,
    STRATEGY_MEAN_REVERSION,
    STRATEGY_TEMPERATURE_LADDER,
    STRATEGY_WEATHER,
)
from core.executor import TradeExecutor
from core.gamma import GammaClient
from core.models import Market, Signal
from core.portfolio import PortfolioManager
from core.risk import RiskManager
from strategies import (
    ArbitrageStrategy,
    EVScannerStrategy,
    MeanReversionStrategy,
    TemperatureLadderStrategy,
    WeatherStrategy,
)
from notifications.discord import send_bot_status
from utils.logger import get_logger
from utils.notifications import notify_portfolio_summary, notify_signal, notify_trade

logger = get_logger(__name__)


class AutonomousBot:
    """
    Main autonomous trading bot.

    Features:
    - Runs enabled strategies
    - Executes trades with risk checks
    - Manages portfolio
    - Sends notifications
    """

    def __init__(self) -> None:
        """Initialize the bot."""
        self.settings = get_settings()
        self.logger = logger

        # Core components
        self.portfolio = PortfolioManager()
        self.risk = RiskManager()
        self.executor = TradeExecutor()
        self.gamma_client = GammaClient()

        # Strategies
        self.strategies: list = []
        self._initialize_strategies()

        # Control
        self.running = False
        self.shutdown_event = asyncio.Event()

        # Statistics
        self.total_signals_generated = 0
        self.total_trades_executed = 0
        self.session_start = datetime.now(timezone.utc)

    def _initialize_strategies(self) -> None:
        """Initialize enabled strategies."""
        enabled_strategies = self.settings.get_strategy_list()

        strategy_classes = {
            STRATEGY_ARBITRAGE: ArbitrageStrategy,
            STRATEGY_WEATHER: WeatherStrategy,
            STRATEGY_TEMPERATURE_LADDER: TemperatureLadderStrategy,
            STRATEGY_EV_SCANNER: EVScannerStrategy,
            STRATEGY_MEAN_REVERSION: MeanReversionStrategy,
        }

        for strategy_name in enabled_strategies:
            if strategy_name in strategy_classes:
                strategy_class = strategy_classes[strategy_name]
                self.strategies.append(strategy_class())
                self.logger.info(f"Initialized strategy: {strategy_name}")

        if not self.strategies:
            self.logger.warning("No strategies enabled!")

    async def run(self) -> None:
        """Main bot loop."""
        self.running = True

        # Log startup
        mode = "DRY RUN" if self.settings.dry_run else "LIVE"
        self.logger.info(f"{'='*50}")
        self.logger.info(f"King Money Maker v2 - Autonomous Mode - {mode}")
        self.logger.info(f"{'='*50}")
        self.logger.info(f"Bankroll: ${self.settings.bankroll:.2f}")
        self.logger.info(f"Max Bet: ${self.settings.max_bet_size:.2f}")
        self.logger.info(f"Kelly Fraction: {self.settings.kelly_fraction:.2%}")
        self.logger.info(f"Min Edge: {self.settings.min_edge:.2%}")
        self.logger.info(f"Strategies: {', '.join(s.name for s in self.strategies)}")
        self.logger.info(f"{'='*50}")

        if self.settings.dry_run:
            self.logger.info("⚠️  RUNNING IN DRY RUN MODE - NO REAL TRADES")
        else:
            self.logger.info("⚠️  RUNNING IN LIVE MODE - REAL MONEY AT RISK")

        # Main loop
        try:
            while self.running:
                await self._scan_cycle()
                await self._wait_until_next_scan()

        except asyncio.CancelledError:
            self.logger.info("Bot stopped by user")
        except Exception as e:
            self.logger.error(f"Bot error: {e}")
        finally:
            await self._shutdown()

    async def _scan_cycle(self) -> None:
        """Execute one scan cycle."""
        cycle_start = datetime.now(timezone.utc)
        self.logger.info(f"Starting scan cycle at {cycle_start.strftime('%H:%M:%S')}")

        # Check risk limits
        if self.risk.should_stop_trading():
            self.logger.warning("Risk limits reached - pausing trading")
            await notify_portfolio_summary(self.portfolio.get_portfolio_metrics())
            return

        # Run each strategy
        all_signals: list[Signal] = []

        for strategy in self.strategies:
            try:
                result = await strategy.scan()
                all_signals.extend(result.signals)
                self.total_signals_generated += len(result.signals)

            except Exception as e:
                self.logger.error(f"Error in {strategy.name} strategy: {e}")

        # Process signals
        for signal in all_signals:
            await self._process_signal(signal)

        # Update portfolio prices
        await self._update_portfolio_prices()

        # Log summary
        cycle_duration = (datetime.now(timezone.utc) - cycle_start).total_seconds()
        self.logger.info(
            f"Cycle complete: {len(all_signals)} signals, "
            f"{cycle_duration:.1f}s, "
            f"balance: ${self.portfolio.balance:.2f}"
        )

        # High-visibility Discord/Telegram alerts for signals found
        if all_signals:
            for signal in all_signals:
                await notify_signal({
                    "strategy": signal.strategy,
                    "market_question": signal.market_question,
                    "signal_type": signal.signal_type.value,
                    "recommended_size": float(signal.recommended_size or 0),
                    "market_price": float(signal.market_price),
                    "edge": float(signal.edge),
                    "confidence": float(signal.confidence),
                    "reasoning": signal.reasoning,
                    "expires_at": signal.expires_at.isoformat() if signal.expires_at else None,
                    "platform": "polymarket",
                })

        # Heartbeat to Discord every 30 cycles (~30 min)
        self._cycle_count = getattr(self, "_cycle_count", 0) + 1
        if self._cycle_count % 30 == 1:
            metrics = self.portfolio.get_portfolio_metrics()
            await send_bot_status(
                webhook_url=self.settings.discord_webhook_url,
                status="Alive",
                markets_scanned=self._cycle_count * 99,
                signals_found=self.total_signals_generated,
                dry_run=self.settings.dry_run,
                bankroll=float(metrics.get("balance", 100)),
            )

    async def _process_signal(self, signal: Signal) -> None:
        """Process a trading signal."""
        # Risk check
        can_trade, reason = self.risk.can_trade(signal)
        if not can_trade:
            self.logger.debug(f"Signal rejected: {reason}")
            return

        # Get market data
        market = await self.gamma_client.get_market(signal.market_id)
        if not market:
            self.logger.warning(f"Could not fetch market: {signal.market_id}")
            return

        # Execute trade
        try:
            order = await self.executor.execute_signal(signal, market)

            if order and order.is_filled:
                self.total_trades_executed += 1

                # Create trade record
                trade = self.executor.create_trade_record(signal, order, market)
                self.portfolio.add_trade(trade)

                # Update P&L (simplified - would need resolution data)
                self.risk.update_pnl(signal.edge * trade.size)

                # Create position
                from core.models import Position, PositionSide

                position = Position(
                    position_id=f"pos_{signal.signal_id}",
                    market_id=market.market_id,
                    market_question=market.question,
                    token_id=signal.token_id,
                    outcome=signal.outcome,
                    side=PositionSide.LONG if signal.side == "BUY" else PositionSide.SHORT,
                    size=trade.size,
                    avg_entry_price=trade.price,
                    cost_basis=trade.value,
                    strategy=signal.strategy,
                )

                self.portfolio.add_position(position)
                self.risk.add_position(position)

                try:
                    await notify_trade({
                        "side": trade.side.value,
                        "size": float(trade.size),
                        "price": float(trade.price),
                        "value": float(trade.value),
                        "edge": float(signal.edge),
                        "market_question": trade.market_question,
                    })
                except Exception as notify_error:
                    self.logger.debug(f"Could not send trade notification: {notify_error}")

        except Exception as e:
            self.logger.error(f"Error executing signal: {e}")

    async def _update_portfolio_prices(self) -> None:
        """Update prices for open positions."""
        if not self.portfolio.positions:
            return

        # Get unique market IDs
        market_ids = set(p.market_id for p in self.portfolio.positions.values())

        for market_id in market_ids:
            try:
                market = await self.gamma_client.get_market(market_id)
                if market:
                    self.portfolio.update_position(market)
                    self.risk.update_position_prices(market)
            except Exception as e:
                self.logger.debug(f"Could not update prices for {market_id}: {e}")

    async def _wait_until_next_scan(self) -> None:
        """Wait until next scan interval."""
        interval = self.settings.scan_interval

        try:
            await asyncio.wait_for(
                self.shutdown_event.wait(),
                timeout=interval,
            )
        except asyncio.TimeoutError:
            pass

    async def _shutdown(self) -> None:
        """Clean shutdown."""
        self.logger.info("Shutting down...")

        # Print portfolio summary
        self.portfolio.print_summary()

        # Send notification
        try:
            await notify_portfolio_summary(self.portfolio.get_portfolio_metrics())
        except Exception as e:
            self.logger.debug(f"Could not send notification: {e}")

        # Cleanup
        for strategy in self.strategies:
            await strategy.cleanup()

        await self.gamma_client.close()

        # Statistics
        session_duration = datetime.now(timezone.utc) - self.session_start
        self.logger.info(f"Session duration: {session_duration}")
        self.logger.info(f"Signals generated: {self.total_signals_generated}")
        self.logger.info(f"Trades executed: {self.total_trades_executed}")

    def stop(self) -> None:
        """Stop the bot."""
        self.running = False
        self.shutdown_event.set()


async def main() -> int:
    """Main entry point."""
    bot = AutonomousBot()

    # Setup signal handlers
    def signal_handler(sig, frame):
        logger.info(f"Received signal {sig}")
        bot.stop()

    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    # Run bot
    await bot.run()

    return 0


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
