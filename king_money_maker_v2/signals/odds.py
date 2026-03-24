"""
External odds comparison for probability estimation.

Cross-references external betting odds and prediction market data
to identify value opportunities.
"""

import asyncio
from decimal import Decimal
from typing import Any, Optional

import httpx

from config import get_settings
from utils.logger import get_logger

logger = get_logger(__name__)


class OddsClient:
    """
    Client for fetching and comparing external odds.

    Compares odds from:
    - Prediction markets (Polymarket)
    - Betting exchanges
    - Bookmakers
    """

    def __init__(self) -> None:
        """Initialize the odds client."""
        self.settings = get_settings()
        self._client: Optional[httpx.AsyncClient] = None

    @property
    def client(self) -> httpx.AsyncClient:
        """Get or create the HTTP client."""
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=30.0)
        return self._client

    async def close(self) -> None:
        """Close the HTTP client."""
        if self._client:
            await self._client.aclose()
            self._client = None

    async def get_external_odds(self, event: str) -> dict[str, Any]:
        """
        Get external odds for an event (placeholder).

        In production, this would integrate with:
        - Odds API
        - Betting exchange APIs
        - Bookmaker feeds

        Args:
            event: Event description.

        Returns:
            Odds data dictionary.
        """
        # Placeholder implementation
        logger.debug(f"Fetching external odds for: {event}")
        return {}

    def compare_odds(
        self,
        polymarket_price: Decimal,
        external_odds: dict[str, Any],
    ) -> dict[str, Any]:
        """
        Compare Polymarket price with external odds.

        Args:
            polymarket_price: Price on Polymarket (0-1).
            external_odds: External odds data.

        Returns:
            Comparison results with edge calculations.
        """
        results = {
            "polymarket_price": float(polymarket_price),
            "external_prices": [],
            "edges": [],
            "best_edge": 0.0,
        }

        # Compare with each external source
        for source, data in external_odds.items():
            if isinstance(data, dict) and "price" in data:
                external_price = Decimal(str(data["price"]))
                edge = float(external_price - polymarket_price)

                results["external_prices"].append({
                    "source": source,
                    "price": float(external_price),
                    "edge": edge,
                })

                if edge > results["best_edge"]:
                    results["best_edge"] = edge

        return results

    def calculate_implied_probability(
        self,
        decimal_odds: float,
    ) -> Decimal:
        """
        Convert decimal odds to implied probability.

        Args:
            decimal_odds: Decimal odds (e.g., 2.0 for even money).

        Returns:
            Implied probability (0-1).
        """
        if decimal_odds <= 1:
            return Decimal("0")

        implied_prob = Decimal("1") / Decimal(str(decimal_odds))

        # Apply bookmaker margin (typically 2-5%)
        # This is a simplification; real calculation requires all outcomes
        margin_adjustment = Decimal("0.95")  # Assume 5% margin
        adjusted = implied_prob * margin_adjustment

        return max(Decimal("0.01"), min(Decimal("0.99"), adjusted))

    def find_arbitrage_opportunities(
        self,
        polymarket_price: Decimal,
        external_prices: dict[str, Decimal],
    ) -> list[dict[str, Any]]:
        """
        Find arbitrage opportunities between markets.

        Args:
            polymarket_price: Price on Polymarket.
            external_prices: Prices on other markets.

        Returns:
            List of arbitrage opportunities.
        """
        opportunities = []

        for source, price in external_prices.items():
            # Check for price discrepancy
            diff = abs(price - polymarket_price)

            # If discrepancy > 2%, it might be an arb opportunity
            if diff > Decimal("0.02"):
                opportunities.append({
                    "source": source,
                    "external_price": float(price),
                    "polymarket_price": float(polymarket_price),
                    "discrepancy": float(diff),
                    "direction": "buy_external_sell_poly" if price > polymarket_price else "buy_poly_sell_external",
                })

        return opportunities


async def compare_odds(
    polymarket_price: Decimal,
    event: str,
) -> dict[str, Any]:
    """
    Compare Polymarket odds with external sources.

    Convenience function.

    Args:
        polymarket_price: Price on Polymarket.
        event: Event description.

    Returns:
        Comparison results.
    """
    client = OddsClient()
    try:
        external_odds = await client.get_external_odds(event)
        return client.compare_odds(polymarket_price, external_odds)
    finally:
        await client.close()
