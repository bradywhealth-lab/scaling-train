#!/usr/bin/env python3
"""
scan_markets.py - Read-only market scanner.

✅ SAFE TO RUN — does NOT place any trades or spend any money.
✅ NO API KEY NEEDED — uses public market data only.

This is your starting point. Run this to see:
1. All active markets on Polymarket
2. Any arbitrage opportunities
3. Weather markets worth investigating
4. Market stats and pricing data

Usage:
    python3 scripts/scan_markets.py
    python3 scripts/scan_markets.py --search "weather"
    python3 scripts/scan_markets.py --arb-only
"""
import sys
import os
import argparse

# Add project root to path so imports work
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

from src.api.markets import fetch_all_markets, filter_markets, search_markets
from src.strategies.arbitrage import ArbitrageStrategy
from src.strategies.weather import WeatherStrategy
from src.utils.math_helpers import is_arbitrage
from loguru import logger


def print_banner():
    print("\n" + "=" * 60)
    print("  👑 KING MONEY MAKER - Market Scanner")
    print("  📊 Read-Only Mode (no trades, no money needed)")
    print("=" * 60 + "\n")


def print_market(market: dict, index: int):
    """Pretty-print one market."""
    q = market.get("question", "Unknown")[:70]
    yes = market.get("yes_price", 0)
    vol = market.get("volume", 0)
    print(f"  {index:3d}. {q}")
    print(f"       YES: ${yes:.2f}  |  NO: ${1-yes:.2f}  |  Vol: ${vol:,.0f}")


def scan_all(search_query=None, arb_only=False):
    """Main scanning function."""
    print_banner()
    
    # Step 1: Fetch markets
    if search_query:
        print(f"🔍 Searching for: '{search_query}'...")
        raw_markets = search_markets(search_query, limit=50)
    else:
        print("📡 Fetching all active markets from Polymarket...")
        raw_markets = fetch_all_markets(limit=200)
    
    if not raw_markets:
        print("❌ No markets found. Check your internet connection.")
        return
    
    print(f"✅ Found {len(raw_markets)} markets\n")
    
    # Step 2: Filter to tradeable markets
    filtered = filter_markets(raw_markets)
    
    if not arb_only:
        # Show top markets by volume
        print("─" * 60)
        print("📈 TOP MARKETS BY VOLUME:")
        print("─" * 60)
        sorted_markets = sorted(filtered, key=lambda x: x["volume"], reverse=True)
        for i, m in enumerate(sorted_markets[:15], 1):
            print_market(m, i)
        print()
    
    # Step 3: Check for arbitrage
    print("─" * 60)
    print("💰 ARBITRAGE SCANNER (risk-free profit opportunities):")
    print("─" * 60)
    arb_strategy = ArbitrageStrategy(min_profit_pct=0.3)
    arb_opps = arb_strategy.scan(raw_markets)
    
    if arb_opps:
        for i, opp in enumerate(arb_opps, 1):
            print(f"  {i}. {opp['question'][:60]}")
            print(f"     YES: ${opp['yes_price']:.3f} + NO: ${opp['no_price']:.3f} "
                  f"= ${opp['total_cost']:.3f}")
            print(f"     💵 Guaranteed profit: ${opp['guaranteed_profit']:.4f} "
                  f"({opp['profit_pct']:.2f}%)")
    else:
        print("  No arbitrage found right now. (Bots snap these up fast!)")
    
    if not arb_only:
        # Step 4: Find weather markets
        print()
        print("─" * 60)
        print("🌦️  WEATHER MARKETS:")
        print("─" * 60)
        weather_strategy = WeatherStrategy()
        weather_markets = weather_strategy.find_weather_markets(raw_markets)
        
        if weather_markets:
            for i, m in enumerate(weather_markets[:10], 1):
                q = m.get("question", "Unknown")[:65]
                prices = m.get("outcomePrices", "")
                try:
                    import json
                    pl = json.loads(prices) if isinstance(prices, str) else prices
                    yes = float(pl[0])
                    print(f"  {i}. {q}")
                    print(f"     YES: ${yes:.2f}  |  NO: ${1-yes:.2f}")
                except (ValueError, IndexError, TypeError):
                    print(f"  {i}. {q}")
        else:
            print("  No weather markets active right now.")
    
    print()
    print("─" * 60)
    print("✅ Scan complete! Markets update every ~60 seconds on Polymarket.")
    print("   Run again to see fresh data.")
    print("─" * 60 + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Scan Polymarket for opportunities")
    parser.add_argument("--search", type=str, help="Search for specific markets")
    parser.add_argument("--arb-only", action="store_true", help="Only show arbitrage")
    args = parser.parse_args()
    
    scan_all(search_query=args.search, arb_only=args.arb_only)
