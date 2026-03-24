"""
Temperature laddering strategy.

Builds a ladder of small YES bets across the most likely temperature rungs
around the forecast center.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from decimal import Decimal

from config.constants import OUTCOME_YES
from core.models import Market, Signal, SignalType, TradeSide
from signals.ecmwf import ECMWFClient
from signals.noaa import NOAAClient, parse_weather_market
from strategies.base import BaseStrategy, StrategyResult

LADDER_WEIGHTS = {
    0: Decimal("1.00"),
    1: Decimal("0.60"),
    2: Decimal("0.35"),
    3: Decimal("0.15"),
}


class TemperatureLadderStrategy(BaseStrategy):
    """Place a ladder of small bets around the most likely temperature outcome."""

    def __init__(self) -> None:
        super().__init__("temperature_ladder")
        self.noaa_client = NOAAClient()
        self.ecmwf_client = ECMWFClient()

    async def generate_signals(self, markets: list[Market]) -> StrategyResult:
        result = StrategyResult()
        ladder_candidates = [market for market in markets if market.is_open and self._is_temperature_market(market)]
        grouped = self._group_markets(ladder_candidates)

        for (location, target_date_key), group_markets in grouped.items():
            target_date = datetime.fromisoformat(target_date_key) if target_date_key else None
            forecast = await self._get_blended_distribution(location, target_date)
            if forecast is None or not forecast.distribution:
                continue

            center_temp = max(forecast.distribution, key=forecast.distribution.get)
            for market in group_markets:
                rung_temp = self._extract_market_temperature_c(market.question)
                if rung_temp is None:
                    continue

                distance = abs(rung_temp - center_temp)
                if distance > 3:
                    continue

                weight = LADDER_WEIGHTS.get(distance)
                if weight is None:
                    continue

                rung_probability = forecast.probability_between(
                    Decimal(rung_temp) - Decimal("0.5"),
                    Decimal(rung_temp) + Decimal("0.5"),
                )
                market_price = market.best_yes_price or Decimal("0.5")
                edge = rung_probability - market_price
                if edge < self.settings.min_edge:
                    continue

                token_id = market.outcome_tokens.get(OUTCOME_YES, "")
                if not token_id:
                    continue

                recommended_size = min(self.settings.max_bet_size * weight, self.settings.max_bet_size)
                if recommended_size < Decimal("1.00"):
                    continue

                signal = Signal(
                    signal_id=f"temp_ladder_{market.market_id}_{rung_temp}",
                    strategy=self.name,
                    signal_type=SignalType.BUY,
                    market_id=market.market_id,
                    market_question=market.question,
                    market_price=market_price,
                    our_probability=rung_probability,
                    confidence=min(Decimal("0.99"), forecast.confidence * (Decimal("0.85") + (weight * Decimal("0.15")))),
                    edge=edge,
                    kelly_fraction=self.settings.kelly_fraction,
                    recommended_size=recommended_size,
                    token_id=token_id,
                    outcome=OUTCOME_YES,
                    side=TradeSide.BUY,
                    reasoning=(
                        f"Temperature ladder rung {rung_temp}C for {location}. "
                        f"Blended forecast center {center_temp}C from {forecast.source}. "
                        f"Estimated YES probability {rung_probability:.1%} vs market {market_price:.1%}."
                    ),
                    metadata={
                        "location": location,
                        "target_date": target_date.isoformat() if target_date else None,
                        "center_temperature_c": str(center_temp),
                        "rung_temperature_c": str(rung_temp),
                        "distance_from_center_c": distance,
                        "ladder_weight": str(weight),
                        "forecast_source": forecast.source,
                        "expected_temperature_c": str(forecast.expected_temperature_c) if forecast.expected_temperature_c is not None else None,
                    },
                )
                result.add_signal(signal)

        return result

    async def _get_blended_distribution(self, location: str, target_date: datetime | None):
        noaa_distribution = await self.noaa_client.get_temperature_distribution(location, target_date)
        ecmwf_distribution = await self.ecmwf_client.get_temperature_distribution(location, target_date)

        if noaa_distribution is None:
            return ecmwf_distribution
        if ecmwf_distribution is None:
            return noaa_distribution

        combined_distribution: dict[int, Decimal] = {}
        for temp_c in set(noaa_distribution.distribution) | set(ecmwf_distribution.distribution):
            combined_distribution[temp_c] = (
                (noaa_distribution.distribution.get(temp_c, Decimal("0")) * Decimal("0.95")) +
                (ecmwf_distribution.distribution.get(temp_c, Decimal("0")) * Decimal("0.90"))
            ) / Decimal("1.85")

        total = sum(combined_distribution.values())
        if total > 0:
            for temp_c in combined_distribution:
                combined_distribution[temp_c] = combined_distribution[temp_c] / total

        expected_temp_c = sum(
            Decimal(temp_c) * probability for temp_c, probability in combined_distribution.items()
        )
        agreement_gap = abs(
            (noaa_distribution.expected_temperature_c or Decimal("0")) -
            (ecmwf_distribution.expected_temperature_c or Decimal("0"))
        )
        confidence = ((noaa_distribution.confidence * Decimal("0.95")) + (ecmwf_distribution.confidence * Decimal("0.90"))) / Decimal("1.85")
        source_suffix = "agreement"
        if agreement_gap <= Decimal("1.0"):
            confidence = min(Decimal("0.99"), confidence * Decimal("1.2"))
        else:
            confidence = max(Decimal("0.01"), confidence - Decimal("0.15"))
            source_suffix = "disagreement"

        noaa_distribution.distribution = combined_distribution
        noaa_distribution.expected_temperature_c = expected_temp_c
        noaa_distribution.confidence = confidence
        noaa_distribution.source = f"NOAA+ECMWF:{source_suffix}"
        return noaa_distribution

    def _group_markets(self, markets: list[Market]) -> dict[tuple[str, str | None], list[Market]]:
        grouped: dict[tuple[str, str | None], list[Market]] = {}
        for market in markets:
            parsed = parse_weather_market(market)
            if not parsed or parsed.get("condition") != "temperature":
                continue
            date_key = parsed["target_date"].isoformat() if parsed.get("target_date") else None
            grouped.setdefault((parsed["location"], date_key), []).append(market)
        return grouped

    def _is_temperature_market(self, market: Market) -> bool:
        question = market.question.lower()
        return "temperature" in question or "high" in question or "low" in question

    def _extract_market_temperature_c(self, question: str) -> int | None:
        match = re.search(r"(-?\d+)\s*(?:°|degrees)?\s*c", question, re.IGNORECASE)
        if not match:
            return None
        return int(match.group(1))
