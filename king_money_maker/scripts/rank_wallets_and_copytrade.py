#!/usr/bin/env python3
"""
Rank wallets by realized performance and optionally dispatch copy orders.

Usage examples:
  python3 scripts/rank_wallets_and_copytrade.py --history data/closed_trades.json --top 20
  python3 scripts/rank_wallets_and_copytrade.py --history data/closed_trades.json --provider kreo --execute
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from typing import Any

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

try:
    from loguru import logger
except ImportError:
    import logging

    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("rank_wallets_and_copytrade")

from src.copy_trading.provider_adapters import CopyOrder, build_provider
from src.copy_trading.wallet_intelligence import (
    ClosedTrade,
    compute_wallet_metrics,
    filter_copy_candidates,
)


def load_closed_trades(path: str) -> list[ClosedTrade]:
    with open(path, "r", encoding="utf-8") as f:
        payload = json.load(f)

    if not isinstance(payload, list):
        raise ValueError("Trade history JSON must be a list of trade objects")

    trades: list[ClosedTrade] = []
    for row in payload:
        trades.append(
            ClosedTrade(
                wallet=str(row["wallet"]),
                market_id=str(row["market_id"]),
                category=str(row.get("category", "other")),
                side=str(row.get("side", "YES")),
                entry_notional_usd=float(row["entry_notional_usd"]),
                pnl_usd=float(row["pnl_usd"]),
                won=bool(row["won"]),
                opened_at_ts=int(row["opened_at_ts"]),
                closed_at_ts=int(row["closed_at_ts"]),
            )
        )
    return trades


def print_rankings(rankings, top_n: int) -> None:
    print("\n=== Wallet Rankings ===")
    for i, item in enumerate(rankings[:top_n], start=1):
        print(
            f"{i:02d}. {item.wallet} | score={item.final_score:.4f} "
            f"| win={item.win_rate:.1%} | trades={item.trades} "
            f"| avg_notional=${item.avg_notional_usd:.2f} | roi={item.roi:.2%} "
            f"| weather={item.weather_win_rate:.1%} ({item.weather_trades})"
        )


def synthesize_copy_orders(
    candidate_wallets,
    *,
    target_notional_usd: float,
    max_notional_usd: float,
    category: str,
) -> list[CopyOrder]:
    """
    Creates placeholder copy orders.
    In production, swap this with a listener that consumes real-time leader fills.
    """
    orders: list[CopyOrder] = []
    for wallet in candidate_wallets:
        # Confidence-scaled notional allocation
        suggested = target_notional_usd * max(wallet.confidence_score, 0.25)
        notional = min(suggested, max_notional_usd, wallet.avg_notional_usd)
        if notional <= 0:
            continue

        orders.append(
            CopyOrder(
                wallet=wallet.wallet,
                platform="polymarket",
                market_id="REPLACE_WITH_REALTIME_SIGNAL_MARKET_ID",
                token_id="REPLACE_WITH_REALTIME_SIGNAL_TOKEN_ID",
                side="BUY",
                price=0.50,
                notional_usd=notional,
                confidence=wallet.final_score,
                category=category,
                opened_at_ts=0,
            )
        )
    return orders


def main() -> None:
    parser = argparse.ArgumentParser(description="Wallet ranking + copy-trade routing")
    parser.add_argument("--history", required=True, help="Path to closed trades JSON")
    parser.add_argument("--top", type=int, default=20, help="How many wallets to print")
    parser.add_argument("--min-win-rate", type=float, default=0.80)
    parser.add_argument("--min-trades", type=int, default=30)
    parser.add_argument("--max-avg-notional", type=float, default=15.0)
    parser.add_argument("--min-weather-win-rate", type=float, default=0.0)
    parser.add_argument("--provider", default="", help="kreo | openclaw | webhook")
    parser.add_argument("--category", default="weather", help="Category focus for routing")
    parser.add_argument("--target-notional", type=float, default=10.0)
    parser.add_argument("--max-notional", type=float, default=15.0)
    parser.add_argument(
        "--execute",
        action="store_true",
        help="Actually send orders. Default is dry-run simulation.",
    )
    args = parser.parse_args()

    trades = load_closed_trades(args.history)
    rankings = compute_wallet_metrics(trades, min_trade_count=args.min_trades)
    print_rankings(rankings, args.top)

    candidates = filter_copy_candidates(
        rankings,
        min_win_rate=args.min_win_rate,
        min_trades=args.min_trades,
        max_avg_notional_usd=args.max_avg_notional,
        min_weather_win_rate=args.min_weather_win_rate,
    )
    print(f"\nQualified candidates: {len(candidates)}")

    if not args.provider:
        print("No provider configured; ranking only.")
        return

    provider = build_provider(args.provider)
    orders = synthesize_copy_orders(
        candidates,
        target_notional_usd=args.target_notional,
        max_notional_usd=args.max_notional,
        category=args.category,
    )

    print(f"Prepared {len(orders)} copy orders for provider={provider.name}.")
    dry_run = not args.execute
    for order in orders:
        try:
            result = provider.send(order, dry_run=dry_run)
            logger.info(f"Dispatch result: {result.get('status')} wallet={order.wallet}")
        except Exception as exc:
            logger.error(f"Failed dispatch for wallet={order.wallet}: {exc}")


if __name__ == "__main__":
    main()

