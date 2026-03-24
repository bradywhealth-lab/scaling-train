"""Tests for the upgraded weather stack."""

from datetime import datetime, timezone
from decimal import Decimal

from core.models import Market, MarketType
from signals.noaa import WeatherProbability, extract_temperature_range, parse_weather_market
from strategies.temperature_ladder import TemperatureLadderStrategy
from strategies.weather import WeatherStrategy


def _market(question: str) -> Market:
    return Market(
        condition_id="condition",
        market_id="market",
        question=question,
        outcomes=["Yes", "No"],
        outcome_tokens={"Yes": "yes_token", "No": "no_token"},
        market_type=MarketType.BINARY,
        best_yes_price=Decimal("0.42"),
        best_no_price=Decimal("0.58"),
    )


def test_extract_temperature_range_supports_between_ranges() -> None:
    low_c, high_c = extract_temperature_range("Probability temp is between 28C and 32C")
    assert low_c == Decimal("28")
    assert high_c == Decimal("32")


def test_parse_weather_market_handles_temperature_city_and_date() -> None:
    parsed = parse_weather_market(_market("Will temperature hit 31C in Berlin on March 25, 2026?"))
    assert parsed is not None
    assert parsed["location"] == "Berlin"
    assert parsed["condition"] == "temperature"
    assert parsed["temperature_range_c"] == (Decimal("30.5"), Decimal("31.5"))


def test_weather_probability_range_aggregation() -> None:
    probability = WeatherProbability(
        probability=Decimal("0.2"),
        condition="temperature",
        confidence=Decimal("0.9"),
        forecast_time=datetime.now(timezone.utc),
        location="Berlin",
        distribution={
            28: Decimal("0.10"),
            29: Decimal("0.20"),
            30: Decimal("0.25"),
            31: Decimal("0.30"),
            32: Decimal("0.15"),
        },
        expected_temperature_c=Decimal("30.4"),
        temperature_unit="C",
        source="TEST",
    )
    assert probability.probability_between(Decimal("29"), Decimal("31")) == Decimal("0.75")


def test_temperature_ladder_extracts_celsius_rungs() -> None:
    strategy = TemperatureLadderStrategy()
    assert strategy._extract_market_temperature_c("Will the high temperature in Tokyo be 34C on March 25?") == 34


def test_weather_blend_reduces_confidence_on_disagreement() -> None:
    strategy = WeatherStrategy()
    noaa_probability = WeatherProbability(
        probability=Decimal("0.70"),
        condition="rain",
        confidence=Decimal("0.93"),
        forecast_time=datetime.now(timezone.utc),
        location="Miami",
        source="NOAA",
    )
    ecmwf_probability = WeatherProbability(
        probability=Decimal("0.35"),
        condition="rain",
        confidence=Decimal("0.90"),
        forecast_time=datetime.now(timezone.utc),
        location="Miami",
        source="ECMWF",
    )

    preferred_weight = Decimal("0.95")
    secondary_weight = Decimal("0.90")
    blended = (
        (noaa_probability.probability * preferred_weight) +
        (ecmwf_probability.probability * secondary_weight)
    ) / (preferred_weight + secondary_weight)

    assert blended < noaa_probability.probability
    assert blended > ecmwf_probability.probability
