#!/usr/bin/env python3
"""
run_bot.py - Main bot entry point.

⚠️ WARNING: This can place REAL trades when DRY_RUN=false!
Start with DRY_RUN=true in your .env file to paper-trade first.

What this does:
1. Connects to your Polymarket account
2. Scans markets on a loop (every 60 seconds by default)
3. Runs your chosen strategies (arbitrage, EV scanner, weather)
4. Places trades when it finds positive-EV opportunities
5. Enforces risk limits (max bet size, daily loss limit)

Usage:
    python3 scripts/run_bot.py              # Run all strategies
    python3 scripts/run_bot.py --dry-run    # Force paper trading
    python3 scripts/run_bot.py --once       # Scan once then exit
"""
import sys
import os
import time
import argparse
import signal

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

from loguru import logger
from config.settings import DRY_RUN, SCAN_INTERVAL, BANKROLL, KELLY_FRACTION, MIN_EDGE
from src.api.client import PolymarketClient
from src.api.markets import fetch_all_markets, filter_markets
from src.api.trading import TradeExecutor
from src.strategies.arbitrage import ArbitrageStrategy
from src.strategies.ev_scanner import EVScanner
from src.strategies.weather import WeatherStrategy

# Global flag for graceful shutdown
running = True


def handle_shutdown(signum, frame):
    """Handle Ctrl+C gracefully."""
    global running
    print("\n\n🛑 Shutdown signal received. Finishing current cycle...")
    running = False


def print_banner(dry_run: bool):
    mode = "🧪 PAPER TRADING (DRY RUN)" if dry_run else "💰 LIVE TRADING"
    print("\n" + "=" * 60)
    print("  👑 KING MONEY MAKER - Trading Bot")
    print(f"  Mode: {mode}")
    print(f"  Bankroll: ${BANKROLL:.2f}  |  Kelly: {KELLY_FRACTION*100:.0f}%")
    print(f"  Min Edge: {MIN_EDGE*100:.1f}%  |  Scan: every {SCAN_INTERVAL}s")
    print("=" * 60 + "\n")


def run_cycle(executor: TradeExecutor, strategies: list):
    """Run one scan-and-trade cycle."""
    logger.info("Starting scan cycle...")
    
    # Fetch fresh market data
    raw_markets = fetch_all_markets(limit=200)
    if not raw_markets:
        logger.warning("No markets fetched. Skipping this cycle.")
        return
    
    filtered = filter_markets(raw_markets)
    logger.info(f"Scanning {len(filtered)} tradeable markets...")
    
    # Run each strategy
    for strategy in strategies:
        signals = strategy.scan(raw_markets)
        
        for signal in signals:
            if strategy.should_trade(signal):
                token_id = ""
                tokens = signal.get("tokens", "")
                # Parse token ID from market data
                if isinstance(tokens, str) and tokens:
                    import json
                    try:
                        token_list = json.loads(tokens)
                        token_id = token_list[0] if token_list else ""
                    except (json.JSONDecodeError, IndexError):
                        pass
                elif isinstance(tokens, list) and tokens:
                    token_id = tokens[0]
                
                if not token_id:
                    logger.debug(f"No token ID for signal, skipping")
                    continue
                
                price = signal.get("yes_price", 0)
                size = signal.get("kelly_bet", 0)
                
                if size > 0 and price > 0:
                    executor.place_order(
                        token_id=token_id,
                        price=price,
                        size=size / price,  # Convert USDC amount to share count
                        side="BUY",
                    )
    
    logger.info("Scan cycle complete.")


def main(dry_run: bool = True, run_once: bool = False):
    """Main bot loop."""
    # Register shutdown handler (Ctrl+C)
    signal.signal(signal.SIGINT, handle_shutdown)
    signal.signal(signal.SIGTERM, handle_shutdown)
    
    print_banner(dry_run)
    
    # Set up client
    client = PolymarketClient()
    
    if not dry_run:
        logger.info("Connecting to Polymarket...")
        if not client.connect():
            logger.error("Failed to connect. Check your .env file.")
            return
    else:
        logger.info("DRY RUN mode — no real trades will be placed.")
    
    # Set up trade executor
    executor = TradeExecutor(client)
    
    # Set up strategies
    strategies = [
        ArbitrageStrategy(min_profit_pct=0.5),
        EVScanner(min_edge=MIN_EDGE, bankroll=BANKROLL, kelly_fraction=KELLY_FRACTION),
    ]
    logger.info(f"Loaded {len(strategies)} strategies: "
                f"{', '.join(s.name for s in strategies)}")
    
    # Main loop
    cycle = 0
    while running:
        cycle += 1
        logger.info(f"── Cycle #{cycle} {'─' * 40}")
        
        try:
            run_cycle(executor, strategies)
        except Exception as e:
            logger.error(f"Error in cycle #{cycle}: {e}")
        
        if run_once:
            break
        
        logger.info(f"Sleeping {SCAN_INTERVAL}s until next scan... (Ctrl+C to stop)")
        # Sleep in small increments so Ctrl+C is responsive
        for _ in range(SCAN_INTERVAL):
            if not running:
                break
            time.sleep(1)
    
    # Shutdown
    print("\n👑 King Money Maker stopped.")
    if executor.trades_today:
        print(f"   Trades this session: {len(executor.trades_today)}")
    print("   See logs/ folder for full activity history.\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run the trading bot")
    parser.add_argument("--dry-run", action="store_true", help="Force paper trading")
    parser.add_argument("--once", action="store_true", help="Run one cycle then exit")
    args = parser.parse_args()
    
    force_dry = DRY_RUN or args.dry_run
    main(dry_run=force_dry, run_once=args.once)
