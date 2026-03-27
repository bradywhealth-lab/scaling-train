"""
Weather strategy using blended NOAA and ECMWF forecasts.

NOAA dominates short-range horizons. ECMWF is preferred in the 3-5 day window.
When both models line up, confidence is increased via double confirmation.
"""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

from config.constants import OUTCOME_NO, OUTCOME_YES
from core.models import Market, Signal, SignalType, TradeSide
from signals.ecmwf import ECMWFClient
from signals.noaa import NOAAClient, WeatherProbability, parse_weather_market
from strategies.base import BaseStrategy, StrategyResult
from utils.logger import get_logger

logger = get_logger(__name__)


class WeatherStrategy(BaseStrategy):
    """Weather trading strategy backed by NOAA + ECMWF."""

    def __init__(self) -> None:
        super().__init__("weather")
        self.noaa_client = NOAAClient()
        self.ecmwf_client = ECMWFClient()
        self.min_forecast_accuracy = Decimal("0.70")  # Lowered from 0.82 to capture more weather edges

    async def generate_signals(self, markets: list[Market]) -> StrategyResult:
        result = StrategyResult()
        weather_keywords = [
            "rain", "snow", "temperature", "tornado", "hurricane",
            "precipitation", "weather", "forecast", "freeze", "frost",
            "heat", "wind", "fog", "storm", "thunder",
        ]

        for market in markets:
            if not market.is_open:
                continue

            question_lower = market.question.lower()
            if not any(keyword in question_lower for keyword in weather_keywords):
                continue

            parsed = parse_weather_market(market)
            if not parsed:
                continue

            try:
                blended_weather = await self._get_blended_weather_probability(parsed)
                if not blended_weather:
                    continue

                signal = self._create_weather_signal(market, blended_weather, parsed)
                if signal:
                    result.add_signal(signal)
            except Exception as exc:
                logger.warning(f"Failed to get weather data for {market.question}: {exc}")

        return result

    async def _get_blended_weather_probability(self, parsed: dict) -> WeatherProbability | None:
        """Choose the best weather model by horizon and blend when both are usable."""
        target_date = parsed.get("target_date")
        if target_date is None:
            target_date = datetime.now(timezone.utc)
        elif target_date.tzinfo is None:
            target_date = target_date.replace(tzinfo=timezone.utc)

        forecast_hours = max(
            Decimal("0"),
            Decimal(str((target_date - datetime.now(timezone.utc)).total_seconds() / 3600)),
        )

        noaa_probability = await self._get_model_probability("NOAA", parsed)
        ecmwf_probability = await self._get_model_probability("ECMWF", parsed)

        preferred_model = "NOAA" if forecast_hours <= Decimal("48") else "ECMWF"
        primary = noaa_probability if preferred_model == "NOAA" else ecmwf_probability
        secondary = ecmwf_probability if preferred_model == "NOAA" else noaa_probability

        if primary is None and secondary is None:
            return None
        if primary is None:
            return secondary
        if secondary is None:
            return primary

        preferred_weight = Decimal("0.95") if preferred_model == "NOAA" else Decimal("0.90")
        secondary_weight = Decimal("0.90") if preferred_model == "NOAA" else Decimal("0.95")
        total_weight = preferred_weight + secondary_weight

        blended_probability = (
            (primary.probability * preferred_weight) + (secondary.probability * secondary_weight)
        ) / total_weight
        blended_confidence = (
            (primary.confidence * preferred_weight) + (secondary.confidence * secondary_weight)
        ) / total_weight

        agreement_gap = abs(primary.probability - secondary.probability)
        if agreement_gap <= Decimal("0.08"):
            blended_confidence = min(Decimal("0.99"), blended_confidence * Decimal("1.2"))
            agreement_state = "agreement"
        else:
            blended_confidence = max(Decimal("0.01"), blended_confidence - Decimal("0.15"))
            agreement_state = "disagreement"

        expected_temperature_c = primary.expected_temperature_c or secondary.expected_temperature_c
        distribution = primary.distribution or secondary.distribution

        return WeatherProbability(
            probability=blended_probability,
            condition=primary.condition,
            confidence=blended_confidence,
            forecast_time=primary.forecast_time,
            location=primary.location,
            distribution=distribution,
            expected_temperature_c=expected_temperature_c,
            temperature_unit=primary.temperature_unit or secondary.temperature_unit,
            source=f"{primary.source}+{secondary.source}:{agreement_state}",
        )

    async def _get_model_probability(self, model_name: str, parsed: dict) -> WeatherProbability | None:
        """Fetch a probability estimate from a single model."""
        location = parsed["location"]
        target_date = parsed.get("target_date")
        condition = parsed["condition"]

        if model_name == "NOAA":
            if condition == "temperature":
                probability = await self.noaa_client.get_temperature_distribution(location, target_date)
            else:
                probability = await self.noaa_client.get_weather_probability(location, condition, target_date)
        else:
            if condition == "temperature":
                probability = await self.ecmwf_client.get_temperature_distribution(location, target_date)
            else:
                temp_range = parsed.get("temperature_range_c")
                if temp_range:
                    probability = await self.ecmwf_client.get_temperature_range_probability(
                        location=location,
                        min_temp_c=temp_range[0],
                        max_temp_c=temp_range[1],
                        target_date=target_date,
                    )
                else:
                    probability = None

        if probability and parsed.get("temperature_range_c"):
            low_c, high_c = parsed["temperature_range_c"]
            probability.probability = probability.probability_between(low_c, high_c)
            probability.condition = f"temperature between {low_c}C and {high_c}C"

        return probability

    def _create_weather_signal(
        self,
        market: Market,
        weather_prob: WeatherProbability,
        parsed: dict,
    ) -> Signal | None:
        question_lower = market.question.lower()
        if any(word in question_lower for word in ["will it", "will there be"]):
            our_probability = weather_prob.probability
            outcome = OUTCOME_YES
        elif any(word in question_lower for word in ["will not", "won't"]):
            our_probability = Decimal("1") - weather_prob.probability
            outcome = OUTCOME_NO
        else:
            our_probability = weather_prob.probability
            outcome = OUTCOME_YES

        market_price = market.best_yes_price if outcome == OUTCOME_YES else market.best_no_price
        market_price = market_price or Decimal("0.5")
        edge = our_probability - market_price

        if edge < self.settings.min_edge:
            return None
        if weather_prob.confidence < self.min_forecast_accuracy:
            return None

        token_id = market.outcome_tokens.get(outcome, "")
        if not token_id:
            return None

        kelly_size = self._calculate_weather_position_size(
            our_probability=our_probability,
            market_price=market_price,
            forecast_confidence=weather_prob.confidence,
        )
        if kelly_size < Decimal("1.00"):
            return None

        signal_type = SignalType.BUY if edge > 0 else SignalType.SELL
        side = TradeSide.BUY if outcome == OUTCOME_YES else TradeSide.SELL

        signal = Signal(
            signal_id=f"weather_{market.market_id}_{weather_prob.forecast_time.strftime('%Y%m%d')}",
            strategy=self.name,
            signal_type=signal_type,
            market_id=market.market_id,
            market_question=market.question,
            market_price=market_price,
            our_probability=our_probability,
            confidence=weather_prob.confidence,
            edge=edge,
            kelly_fraction=self.settings.kelly_fraction,
            recommended_size=kelly_size,
            token_id=token_id,
            outcome=outcome,
            side=side,
            reasoning=(
                f"Weather blend for {parsed['location']}: {weather_prob.source} estimates "
                f"{weather_prob.condition} at {weather_prob.probability:.1%} "
                f"with confidence {weather_prob.confidence:.1%}. "
                f"Market price {market_price:.4f}; edge {edge:.2%}."
            ),
            metadata={
                "location": parsed["location"],
                "condition": parsed["condition"],
                "target_date": parsed.get("target_date").isoformat() if parsed.get("target_date") else None,
                "forecast_time": weather_prob.forecast_time.isoformat(),
                "weather_probability": str(weather_prob.probability),
                "forecast_confidence": str(weather_prob.confidence),
                "weather_source": weather_prob.source,
                "expected_temperature_c": str(weather_prob.expected_temperature_c) if weather_prob.expected_temperature_c is not None else None,
                "temperature_distribution": {str(k): str(v) for k, v in weather_prob.distribution.items()},
                "is_weather_strategy": True,
            },
        )

        self.logger.info(
            f"WEATHER {parsed['location']} | {weather_prob.source} | "
            f"Our {our_probability:.1%} | Market {market_price:.4f} | Edge {edge:.2%}"
        )
        return signal

    def _calculate_weather_position_size(
        self,
        our_probability: Decimal,
        market_price: Decimal,
        forecast_confidence: Decimal,
    ) -> Decimal:
        """Size weather positions using Kelly scaled by forecast confidence."""
        from utils.kelly import calculate_kelly_fraction

        base_size = calculate_kelly_fraction(
            our_probability,
            market_price,
            self.settings.kelly_fraction,
            self.settings.bankroll,
        )
        adjusted_size = base_size * (forecast_confidence / Decimal("0.95"))
        return min(adjusted_size, self.settings.max_bet_size)
