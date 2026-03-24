"""
Generic expected value scanner strategy.

Scans all markets and identifies +EV opportunities using
various probability sources.
"""

import asyncio
from decimal import Decimal
from typing import Optional

from config import get_settings
from config.constants import OUTCOME_YES
from core.models import Market, Signal, SignalType, TradeSide
from core.gamma import GammaClient
from strategies.base import BaseStrategy, StrategyResult
from utils.kelly import calculate_kelly_fraction
from utils.math_helpers import calculate_expected_value, calculate_implied_probability
from utils.logger import get_logger

logger = get_logger(__name__)


class EVScannerStrategy(BaseStrategy):
    """
    Generic expected value scanner.

    Scans markets for +EV opportunities by:
    1. Comparing market prices to external probability sources
    2. Identifying mispriced markets
    3. Using probability estimates from various signals

    Can be extended with custom probability sources.
    """

    def __init__(self) -> None:
        """Initialize the EV scanner."""
        super().__init__("ev_scanner")
        self.gamma_client = GammaClient()

        # Probability source weights
        self.source_weights = {
            "noaa": 0.95,
            "news": 0.70,
            "odds": 0.85,
            "technical": 0.60,
        }

    async def generate_signals(
        self,
        markets: list[Market],
    ) -> StrategyResult:
        """
        Scan markets for +EV opportunities.

        Args:
            markets: List of markets to scan.

        Returns:
            StrategyResult with EV signals.
        """
        result = StrategyResult()

        for market in markets:
            if not self.should_trade_market(market):
                continue

            # Get probability estimate
            probability_data = await self._estimate_probability(market)

            if not probability_data:
                continue

            # Calculate EV
            ev = calculate_expected_value(
                probability=probability_data["probability"],
                market_price=probability_data["market_price"],
            )

            # Check if +EV
            if ev > 0 and ev >= self.settings.min_edge:
                signal = self._create_ev_signal(
                    market,
                    probability_data,
                    ev,
                )
                if signal:
                    result.add_signal(signal)

        return result

    async def _estimate_probability(self, market: Market) -> Optional[dict]:
        """
        Estimate probability for a market using available sources.

        Args:
            market: Market to estimate for.

        Returns:
            Dictionary with probability and metadata, or None.
        """
        estimates = []

        # Start with market implied probability
        market_price = market.best_yes_price or Decimal("0.5")
        estimates.append({
            "source": "market",
            "probability": market_price,
            "weight": 0.5,
        })

        # Try weather probability
        question_lower = market.question.lower()
        if any(word in question_lower for word in ["rain", "snow", "temperature", "weather", "forecast"]):
            try:
                from signals.noaa import parse_weather_market, NOAAClient

                parsed = parse_weather_market(market)
                if parsed:
                    noaa_client = NOAAClient()
                    try:
                        weather_prob = await noaa_client.get_weather_probability(
                            location=parsed["location"],
                            condition=parsed.get("condition", ""),
                            target_date=parsed.get("target_date"),
                        )
                        if weather_prob:
                            estimates.append({
                                "source": "noaa",
                                "probability": weather_prob.probability,
                                "weight": self.source_weights["noaa"] * weather_prob.confidence,
                            })
                    finally:
                        await noaa_client.close()
            except Exception as e:
                logger.debug(f"Could not get weather probability: {e}")

        # Try news sentiment
        try:
            from signals.news import NewsClient

            news_client = NewsClient()
            try:
                # Extract keywords from market
                keywords = self._extract_keywords(market.question)

                sentiment = await news_client.get_market_sentiment(
                    market_question=market.question,
                    keywords=keywords,
                )

                if sentiment["sentiment"] != "neutral" and sentiment["confidence"] > 0.5:
                    # Convert sentiment to probability adjustment
                    if sentiment["sentiment"] == "positive":
                        adjusted_prob = market_price + (Decimal(str(sentiment["average_score"])) * Decimal("0.2"))
                    else:  # negative
                        adjusted_prob = market_price - (Decimal(str(abs(sentiment["average_score"]))) * Decimal("0.2"))

                    adjusted_prob = max(Decimal("0.01"), min(Decimal("0.99"), adjusted_prob))

                    estimates.append({
                        "source": "news",
                        "probability": adjusted_prob,
                        "weight": self.source_weights["news"] * Decimal(str(sentiment["confidence"])),
                    })
            finally:
                await news_client.close()
        except Exception as e:
            logger.debug(f"Could not get news sentiment: {e}")

        # Combine estimates using weighted average
        if not estimates:
            return None

        total_weight = sum(est["weight"] for est in estimates)
        if total_weight == 0:
            return None

        weighted_prob = sum(
            est["probability"] * est["weight"]
            for est in estimates
        ) / total_weight

        # Calculate edge
        edge = weighted_prob - market_price

        return {
            "probability": weighted_prob,
            "market_price": market_price,
            "edge": edge,
            "estimates": estimates,
            "confidence": min(Decimal("1.0"), total_weight / Decimal("2.0")),
        }

    def _extract_keywords(self, text: str) -> list[str]:
        """Extract relevant keywords from market question."""
        # Remove common words
        stop_words = {
            "will", "the", "a", "an", "is", "are", "was", "were",
            "be", "by", "on", "in", "at", "to", "for", "of", "with",
        }

        words = text.lower().replace("?", "").split()
        keywords = [w for w in words if w not in stop_words and len(w) > 2]

        return keywords[:5]  # Return top 5 keywords

    def _create_ev_signal(
        self,
        market: Market,
        probability_data: dict,
        ev: Decimal,
    ) -> Optional[Signal]:
        """
        Create an EV-based trading signal.

        Args:
            market: Target market.
            probability_data: Probability estimates.
            ev: Expected value.

        Returns:
            Signal or None.
        """
        our_probability = probability_data["probability"]
        market_price = probability_data["market_price"]
        edge = probability_data["edge"]

        # Determine side
        if our_probability > market_price:
            side = TradeSide.BUY
            outcome = OUTCOME_YES
        else:
            side = TradeSide.SELL
            outcome = "No"  # Would need proper token lookup

        # Get token ID
        token_id = market.outcome_tokens.get(outcome, "")
        if not token_id:
            return None

        # Calculate position size
        kelly_size = calculate_kelly_fraction(
            our_probability,
            market_price,
            self.settings.kelly_fraction * probability_data.get("confidence", Decimal("0.7")),
            self.settings.bankroll,
        )

        kelly_size = min(kelly_size, self.settings.max_bet_size)

        if kelly_size < Decimal("1.00"):
            return None

        # Create reasoning
        sources = ", ".join(set(est["source"] for est in probability_data["estimates"]))
        reasoning = (
            f"EV Scanner: Our probability {our_probability:.2%} "
            f"vs market {market_price:.4f}. "
            f"Sources: {sources}. EV: ${ev:.4f}"
        )

        signal = Signal(
            signal_id=f"ev_{market.market_id}",
            strategy=self.name,
            signal_type=SignalType.BUY if edge > 0 else SignalType.SELL,
            market_id=market.market_id,
            market_question=market.question,
            market_price=market_price,
            our_probability=our_probability,
            confidence=probability_data.get("confidence", Decimal("0.7")),
            edge=edge,
            kelly_fraction=self.settings.kelly_fraction,
            recommended_size=kelly_size,
            token_id=token_id,
            outcome=outcome,
            side=side,
            reasoning=reasoning,
            metadata={
                "sources": [est["source"] for est in probability_data["estimates"]],
                "individual_estimates": [
                    {k: str(v) if isinstance(v, Decimal) else v
                     for k, v in est.items() if k != "weight"}
                    for est in probability_data["estimates"]
                ],
                "is_ev_strategy": True,
            },
        )

        logger.info(
            f"📊 EV: {market.question[:50]}... "
            f"| Prob: {our_probability:.2%} "
            f"| Market: {market_price:.4f} "
            f"| Edge: {edge:.2%}"
        )

        return signal

    async def cleanup(self) -> None:
        """Clean up resources."""
        await self.gamma_client.close()
        await super().cleanup()
