#!/usr/bin/env python3
"""
Opportunity Scanner - Finds arbitrage and value bets in Polymarket markets.

Read-only scanner that fetches live markets and identifies trading opportunities.
Specifically checks FIFA World Cup qualifying markets and other high-value opportunities.

Usage:
    python scripts/check_opportunities.py
    python scripts/check_opportunities.py --bankroll 1000
    python scripts/check_opportunities.py --min-edge 0.10
"""

import argparse
import asyncio
import sys
from dataclasses import dataclass
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from config import get_settings
from core.gamma import GammaClient
from core.models import Market
from utils.kelly import calculate_kelly_fraction
from utils.logger import get_logger

logger = get_logger(__name__)

# FIFA World Cup 2026 Qualifying markets to monitor
# Expected prices for reference (these may change)
FIFA_TEAMS = {
    "Poland": {"expected_yes": Decimal("0.35"), "keywords": ["Poland", "poland"]},
    "Italy": {"expected_yes": Decimal("0.665"), "keywords": ["Italy", "italy"]},
    "Ukraine": {"expected_yes": Decimal("0.295"), "keywords": ["Ukraine", "ukraine"]},
    "Sweden": {"expected_yes": Decimal("0.315"), "keywords": ["Sweden", "sweden"]},
}


@dataclass
class Opportunity:
    """A trading opportunity found in a market."""
    market_id: str
    question: str
    outcome: str  # "YES" or "NO"
    market_price: Decimal
    our_probability: Decimal
    edge: Decimal
    kelly_bet: Decimal
    expected_value: Decimal
    end_time: datetime | None
    liquidity: Decimal
    reasoning: str


class OpportunityScanner:
    """
    Scans Polymarket for trading opportunities.

    Features:
    - Fetches live markets from Gamma API
    - Identifies arbitrage opportunities
    - Calculates Kelly criterion bet sizes
    - Reports FIFA World Cup qualifying markets
    """

    def __init__(self, bankroll: Decimal = Decimal("100")) -> None:
        """
        Initialize the scanner.

        Args:
            bankroll: Bankroll for Kelly calculations.
        """
        self.settings = get_settings()
        self.bankroll = bankroll
        self.kelly_fraction = self.settings.kelly_fraction
        self.min_edge = self.settings.min_edge
        self.gamma_client = GammaClient()
        self.logger = logger

    async def scan_opportunities(
        self,
        limit: int = 200,
        min_edge: Decimal | None = None,
        min_liquidity: Decimal = Decimal("1000"),
    ) -> list[Opportunity]:
        """
        Scan markets for trading opportunities.

        Args:
            limit: Maximum number of markets to scan.
            min_edge: Minimum edge required (default from settings).
            min_liquidity: Minimum liquidity required.

        Returns:
            List of opportunities found.
        """
        if min_edge is None:
            min_edge = self.min_edge

        self.logger.info(f"Scanning up to {limit} markets for opportunities...")
        self.logger.info(f"Bankroll: ${self.bankroll:.2f}")
        self.logger.info(f"Kelly Fraction: {self.kelly_fraction:.2%}")
        self.logger.info(f"Min Edge: {min_edge:.2%}")
        self.logger.info(f"Min Liquidity: ${min_liquidity:.2f}")

        # Fetch markets
        markets = await self.gamma_client.get_markets(limit=limit, active=True)
        self.logger.info(f"Fetched {len(markets)} active markets")

        opportunities = []

        # Check each market for opportunities
        for market in markets:
            market_opps = self._analyze_market(market, min_edge, min_liquidity)
            opportunities.extend(market_opps)

        # Sort by edge descending
        opportunities.sort(key=lambda o: o.edge, reverse=True)

        return opportunities

    def _analyze_market(
        self,
        market: Market,
        min_edge: Decimal,
        min_liquidity: Decimal,
    ) -> list[Opportunity]:
        """Analyze a single market for opportunities."""
        opportunities = []

        # Skip markets with low liquidity
        if market.liquidity < min_liquidity:
            return opportunities

        # Check YES price
        if market.best_yes_price:
            yes_opp = self._check_outcome(
                market, "YES", market.best_yes_price, min_edge
            )
            if yes_opp:
                opportunities.append(yes_opp)

        # Check NO price (convert: NO price = 1 - YES price)
        if market.best_no_price:
            no_price = market.best_no_price
            no_opp = self._check_outcome(
                market, "NO", no_price, min_edge
            )
            if no_opp:
                opportunities.append(no_opp)

        return opportunities

    def _check_outcome(
        self,
        market: Market,
        outcome: str,
        market_price: Decimal,
        min_edge: Decimal,
    ) -> Opportunity | None:
        """
        Check a specific outcome for value.

        Args:
            market: The market to check.
            outcome: "YES" or "NO".
            market_price: Current market price.
            min_edge: Minimum edge required.

        Returns:
            Opportunity if edge exists, None otherwise.
        """
        # Determine our probability estimate
        our_probability, reasoning = self._estimate_probability(market, outcome, market_price)

        if our_probability is None:
            return None

        # Calculate edge
        edge = our_probability - market_price

        # Skip if no edge
        if edge < min_edge:
            return None

        # Calculate Kelly bet size
        kelly_bet = calculate_kelly_fraction(
            our_probability=our_probability,
            market_price=market_price,
            kelly_fraction=self.kelly_fraction,
            bankroll=self.bankroll,
        )

        # Calculate expected value
        if outcome == "YES":
            ev = (our_probability * (Decimal("1") - market_price)) - (
                (Decimal("1") - our_probability) * market_price
            )
        else:  # NO
            ev = (our_probability * (Decimal("1") - market_price)) - (
                (Decimal("1") - our_probability) * market_price
            )

        return Opportunity(
            market_id=market.market_id,
            question=market.question,
            outcome=outcome,
            market_price=market_price,
            our_probability=our_probability,
            edge=edge,
            kelly_bet=kelly_bet,
            expected_value=ev,
            end_time=market.end_time,
            liquidity=market.liquidity,
            reasoning=reasoning,
        )

    def _estimate_probability(
        self,
        market: Market,
        outcome: str,
        market_price: Decimal,
    ) -> tuple[Decimal | None, str]:
        """
        Estimate probability for a market outcome.

        Args:
            market: The market.
            outcome: "YES" or "NO".
            market_price: Current market price.

        Returns:
            Tuple of (probability, reasoning) or (None, "") if no estimate.
        """
        question_lower = market.question.lower()

        # Check for FIFA World Cup qualifying markets
        for team, info in FIFA_TEAMS.items():
            if any(keyword in question_lower for keyword in info["keywords"]):
                # This is a FIFA qualifying market
                expected_yes = info["expected_yes"]

                if outcome == "YES":
                    # Use our expected price as probability
                    # Add margin if market price differs significantly
                    if abs(market_price - expected_yes) > Decimal("0.05"):
                        # Market disagrees with our assessment - potential value
                        return expected_yes, f"FIFA qualifying: {team} (expected {expected_yes:.2%})"
                    else:
                        # Market aligns with our view - no edge
                        return None, ""

                elif outcome == "NO":
                    # NO probability = 1 - YES probability
                    expected_no = Decimal("1") - expected_yes
                    if abs(market_price - expected_no) > Decimal("0.05"):
                        return expected_no, f"FIFA qualifying: {team} NO (expected {expected_no:.2%})"
                    else:
                        return None, ""

        # Generic mean reversion for mispriced markets
        # If price is very low (<0.10), true probability might be higher
        if market_price < Decimal("0.10"):
            adjusted_prob = market_price * Decimal("1.5")  # 50% boost
            if adjusted_prob < Decimal("0.30"):  # Cap at 30%
                return adjusted_prob, f"Mean reversion: very low price {market_price:.2%}"

        # If price is very high (>0.90), true probability might be lower
        if market_price > Decimal("0.90"):
            adjusted_prob = market_price * Decimal("0.85")  # 15% discount
            if adjusted_prob > Decimal("0.70"):
                return adjusted_prob, f"Mean reversion: very high price {market_price:.2%}"

        return None, ""

    def print_opportunities(self, opportunities: list[Opportunity], top_n: int = 10) -> None:
        """Print formatted opportunity report."""
        print("\n" + "=" * 100)
        print(" " * 30 + "💰 TRADING OPPORTUNITIES 💰")
        print("=" * 100)

        if not opportunities:
            print("\n✅ No opportunities found matching criteria.")
            print("   Markets are efficiently priced.")
            print()
            return

        # Print FIFA World Cup section if any exist
        fifa_opps = [o for o in opportunities if "FIFA" in o.reasoning]
        if fifa_opps:
            print("\n🏆 FIFA WORLD CUP QUALIFYING MARKETS")
            print("   " + "-" * 80)
            for opp in fifa_opps:
                self._print_opportunity(opp)

        # Print top opportunities
        top_opps = opportunities[:top_n]
        print(f"\n📊 TOP {len(top_opps)} OPPORTUNITIES")
        print("   " + "-" * 80)

        for i, opp in enumerate(top_opps, 1):
            print(f"\n#{i}")
            self._print_opportunity(opp)

        # Summary
        print("\n" + "=" * 100)
        print("SUMMARY")
        print("=" * 100)
        print(f"Total Opportunities: {len(opportunities)}")
        print(f"FIFA Qualifying: {len(fifa_opps)}")
        print(f"Bankroll: ${self.bankroll:.2f}")
        print(f"Kelly Fraction: {self.kelly_fraction:.2%}")

        total_kelly = sum(o.kelly_bet for o in opportunities)
        print(f"Total Recommended Bets: ${total_kelly:.2f}")
        print(f"Bankroll Usage: {(total_kelly / self.bankroll * 100):.1f}%")
        print()

    def _print_opportunity(self, opp: Opportunity) -> None:
        """Print a single opportunity."""
        print(f"   Market: {opp.question[:70]}...")
        print(f"   Action: {opp.outcome} @ {opp.market_price:.2%}")
        print(f"   Edge: {opp.edge:.2%}  |  "
              f"Our Prob: {opp.our_probability:.2%}  |  "
              f"EV: ${opp.expected_value:.2f} per $1")
        print(f"   Kelly Bet: ${opp.kelly_bet:.2f}  |  "
              f"Liquidity: ${opp.liquidity:,.2f}")

        if opp.end_time:
            days_remaining = (opp.end_time - datetime.now(timezone.utc)).days
            print(f"   Expires: {days_remaining} days")

        print(f"   Reasoning: {opp.reasoning}")

    async def close(self) -> None:
        """Clean up resources."""
        await self.gamma_client.close()


async def main() -> int:
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Scan Polymarket for trading opportunities"
    )
    parser.add_argument(
        "--bankroll",
        type=float,
        default=100.0,
        help="Bankroll in USDC for Kelly calculations (default: 100)",
    )
    parser.add_argument(
        "--min-edge",
        type=float,
        default=None,
        help="Minimum edge required (0.0-1.0, default from settings)",
    )
    parser.add_argument(
        "--min-liquidity",
        type=float,
        default=1000.0,
        help="Minimum liquidity in USDC (default: 1000)",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=200,
        help="Maximum markets to scan (default: 200)",
    )
    parser.add_argument(
        "--top",
        type=int,
        default=10,
        help="Number of top opportunities to display (default: 10)",
    )
    parser.add_argument(
        "--fifa-only",
        action="store_true",
        help="Only show FIFA World Cup qualifying markets",
    )

    args = parser.parse_args()

    # Convert args to Decimal where needed
    bankroll = Decimal(str(args.bankroll))
    min_edge = Decimal(str(args.min_edge)) if args.min_edge is not None else None
    min_liquidity = Decimal(str(args.min_liquidity))

    # Run scanner
    scanner = OpportunityScanner(bankroll=bankroll)

    try:
        opportunities = await scanner.scan_opportunities(
            limit=args.limit,
            min_edge=min_edge,
            min_liquidity=min_liquidity,
        )

        # Filter if FIFA-only mode
        if args.fifa_only:
            opportunities = [o for o in opportunities if "FIFA" in o.reasoning]
            print("\n🏆 FIFA WORLD CUP QUALIFYING - ONLY MODE")
            print("   " + "-" * 80)

        scanner.print_opportunities(opportunities, args.top)

        return 0

    except Exception as e:
        logger.error(f"Scanner failed: {e}")
        return 1

    finally:
        await scanner.close()


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
