"""
NOAA weather API client for weather-based probability estimates.

NOAA is strongest on 0-48 hour forecasts and serves as the short-horizon
model in the dual-model weather stack.
"""

import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from math import exp
from typing import Any, Optional

import httpx

from config import get_settings
from core.models import Market
from utils.logger import get_logger

logger = get_logger(__name__)

NOAA_API_BASE = "https://api.weather.gov"
NOAA_POINT_URL = f"{NOAA_API_BASE}/points/{{latitude}},{{longitude}}"

CITY_COORDINATES: dict[str, tuple[float, float]] = {
    "new york": (40.7128, -74.0060),
    "nyc": (40.7128, -74.0060),
    "london": (51.5072, -0.1276),
    "buenos aires": (-34.6037, -58.3816),
    "miami": (25.7617, -80.1918),
    "chicago": (41.8781, -87.6298),
    "seoul": (37.5665, 126.9780),
    "tokyo": (35.6762, 139.6503),
    "sydney": (-33.8688, 151.2093),
    "paris": (48.8566, 2.3522),
    "berlin": (52.5200, 13.4050),
    "los angeles": (34.0522, -118.2437),
    "houston": (29.7604, -95.3698),
    "phoenix": (33.4484, -112.0740),
    "boston": (42.3601, -71.0589),
    "seattle": (47.6062, -122.3321),
    "denver": (39.7392, -104.9903),
    "san francisco": (37.7749, -122.4194),
}


def normalize_location(location: str) -> str:
    """Normalize a location string for city matching."""
    return re.sub(r"[^a-z ]+", "", location.lower()).strip()


def to_celsius(value: Decimal, unit: str) -> Decimal:
    """Convert a temperature to Celsius."""
    if unit.lower().startswith("c"):
        return value
    return (value - Decimal("32")) * Decimal("5") / Decimal("9")


def extract_temperature_range(text: str) -> tuple[Decimal, Decimal] | None:
    """Extract a temperature range from text and return it in Celsius."""
    between_match = re.search(
        r"between\s+(-?\d+(?:\.\d+)?)\s*(?:°|degrees)?\s*([cf])\s*(?:and|to|-)\s*(-?\d+(?:\.\d+)?)\s*(?:°|degrees)?\s*([cf])",
        text,
        re.IGNORECASE,
    )
    if between_match:
        low_c = to_celsius(Decimal(between_match.group(1)), between_match.group(2))
        high_c = to_celsius(Decimal(between_match.group(3)), between_match.group(4))
        return (min(low_c, high_c), max(low_c, high_c))

    exact_match = re.search(r"(-?\d+(?:\.\d+)?)\s*(?:°|degrees)?\s*([cf])", text, re.IGNORECASE)
    if exact_match:
        temp_c = to_celsius(Decimal(exact_match.group(1)), exact_match.group(2))
        return (temp_c - Decimal("0.5"), temp_c + Decimal("0.5"))

    return None


def build_temperature_distribution(
    expected_temp_c: Decimal,
    sigma_c: Decimal,
    window_c: int = 8,
) -> dict[int, Decimal]:
    """Build a discrete Gaussian-like distribution centered on a temperature."""
    center = float(expected_temp_c)
    sigma = max(float(sigma_c), 0.75)
    weights: dict[int, float] = {}

    for temp_c in range(int(center) - window_c, int(center) + window_c + 1):
        exponent = -((temp_c - center) ** 2) / (2 * sigma ** 2)
        weights[temp_c] = exp(exponent)

    total = sum(weights.values()) or 1.0
    distribution = {temp_c: Decimal(str(weight / total)) for temp_c, weight in weights.items()}
    diff = Decimal("1") - sum(distribution.values())
    distribution[max(distribution, key=distribution.get)] += diff
    return distribution


@dataclass
class WeatherProbability:
    """Probability estimate from weather data."""

    probability: Decimal
    condition: str
    confidence: Decimal
    forecast_time: datetime
    location: str
    distribution: dict[int, Decimal] = field(default_factory=dict)
    expected_temperature_c: Decimal | None = None
    temperature_unit: str | None = None
    source: str = "NOAA"

    def probability_between(self, min_temp_c: Decimal, max_temp_c: Decimal) -> Decimal:
        """Return the probability that temperature falls within a range."""
        if self.distribution:
            return min(
                Decimal("1"),
                max(
                    Decimal("0"),
                    sum(
                        probability
                        for temp_c, probability in self.distribution.items()
                        if min_temp_c <= Decimal(temp_c) <= max_temp_c
                    ),
                ),
            )

        if self.expected_temperature_c is None:
            return self.probability

        if min_temp_c <= self.expected_temperature_c <= max_temp_c:
            return max(self.probability, Decimal("0.55"))

        distance = min(
            abs(self.expected_temperature_c - min_temp_c),
            abs(self.expected_temperature_c - max_temp_c),
        )
        return max(Decimal("0.01"), self.probability - (distance * Decimal("0.12")))


class NOAAClient:
    """Client for the NOAA Weather API."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self._client: Optional[httpx.AsyncClient] = None

    @property
    def client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(
                timeout=30.0,
                headers={
                    "User-Agent": "KingMoneyMaker/2.0 (contact@example.com)",
                    "Accept": "application/geo+json",
                },
            )
        return self._client

    async def close(self) -> None:
        if self._client:
            await self._client.aclose()
            self._client = None

    async def get_forecast(self, latitude: float, longitude: float) -> Optional[dict[str, Any]]:
        """Get the NOAA point forecast document for a location."""
        try:
            point_url = NOAA_POINT_URL.format(latitude=latitude, longitude=longitude)
            response = await self.client.get(point_url)
            response.raise_for_status()
            forecast_url = response.json().get("properties", {}).get("forecast")

            if not forecast_url:
                logger.warning(f"No NOAA forecast URL for {latitude}, {longitude}")
                return None

            forecast_response = await self.client.get(forecast_url)
            forecast_response.raise_for_status()
            return forecast_response.json()
        except Exception as exc:
            logger.warning(f"Failed to get NOAA forecast: {exc}")
            return None

    async def get_weather_probability(
        self,
        location: str,
        condition: str,
        target_date: Optional[datetime] = None,
    ) -> Optional[WeatherProbability]:
        """Get a condition probability estimate for a city and date."""
        coords = await self._geocode_location(location)
        if not coords:
            logger.warning(f"Could not geocode location: {location}")
            return None

        forecast_data = await self.get_forecast(*coords)
        if not forecast_data:
            return None

        return self._parse_forecast_probability(forecast_data, condition, target_date, location)

    async def get_temperature_distribution(
        self,
        location: str,
        target_date: Optional[datetime] = None,
    ) -> Optional[WeatherProbability]:
        """Get a probabilistic temperature estimate for a city/date."""
        coords = await self._geocode_location(location)
        if not coords:
            logger.warning(f"Could not geocode location: {location}")
            return None

        forecast_data = await self.get_forecast(*coords)
        if not forecast_data:
            return None

        period = self._select_relevant_period(forecast_data, target_date)
        if not period:
            return None

        forecast_time = datetime.fromisoformat(period["startTime"].replace("Z", "+00:00"))
        raw_temp = period.get("temperature")
        if raw_temp is None:
            return None

        unit = str(period.get("temperatureUnit", "F"))
        expected_temp_c = to_celsius(Decimal(str(raw_temp)), unit)
        horizon_hours = max(
            Decimal("0"),
            Decimal(str((forecast_time - datetime.now(timezone.utc)).total_seconds() / 3600)),
        )
        sigma_c = Decimal("1.75") + (horizon_hours / Decimal("72")) * Decimal("1.25")
        distribution = build_temperature_distribution(expected_temp_c, sigma_c)
        confidence = Decimal("0.93") if horizon_hours <= Decimal("48") else Decimal("0.85")

        return WeatherProbability(
            probability=max(distribution.values()),
            condition="temperature",
            confidence=confidence,
            forecast_time=forecast_time,
            location=location,
            distribution=distribution,
            expected_temperature_c=expected_temp_c,
            temperature_unit="C",
            source="NOAA",
        )

    async def _geocode_location(self, location: str) -> Optional[tuple[float, float]]:
        location_lower = normalize_location(location)
        for city, coords in CITY_COORDINATES.items():
            if city in location_lower:
                return coords
        return None

    def _select_relevant_period(
        self,
        forecast_data: dict[str, Any],
        target_date: Optional[datetime],
    ) -> dict[str, Any] | None:
        """Choose the forecast period nearest the target date."""
        periods = forecast_data.get("properties", {}).get("periods", [])
        target = target_date.astimezone(timezone.utc) if target_date else datetime.now(timezone.utc)
        best_period: dict[str, Any] | None = None
        best_gap: float | None = None

        for period in periods[:14]:
            try:
                period_time = datetime.fromisoformat(period.get("startTime", "").replace("Z", "+00:00"))
            except ValueError:
                continue

            gap = abs((period_time - target).total_seconds())
            if best_gap is None or gap < best_gap:
                best_gap = gap
                best_period = period

        return best_period

    def _parse_forecast_probability(
        self,
        forecast_data: dict[str, Any],
        condition: str,
        target_date: Optional[datetime],
        location: str,
    ) -> Optional[WeatherProbability]:
        """Parse NOAA forecast data into a WeatherProbability."""
        period = self._select_relevant_period(forecast_data, target_date)
        if not period:
            return None

        try:
            forecast_time = datetime.fromisoformat(period["startTime"].replace("Z", "+00:00"))
        except (KeyError, ValueError):
            return None

        condition_lower = condition.lower()
        probability = self._extract_condition_probability(period, condition_lower)
        if probability is None:
            return None

        confidence = Decimal("0.93") if forecast_time <= datetime.now(timezone.utc) + timedelta(days=2) else Decimal("0.85")
        weather_probability = WeatherProbability(
            probability=probability,
            condition=condition,
            confidence=confidence,
            forecast_time=forecast_time,
            location=location,
            source="NOAA",
        )

        if "temperature" in condition_lower or "temp" in condition_lower:
            raw_temp = period.get("temperature")
            if raw_temp is not None:
                unit = str(period.get("temperatureUnit", "F"))
                expected_temp_c = to_celsius(Decimal(str(raw_temp)), unit)
                weather_probability.expected_temperature_c = expected_temp_c
                weather_probability.temperature_unit = "C"
                weather_probability.distribution = build_temperature_distribution(expected_temp_c, Decimal("2.0"))

        return weather_probability

    def _extract_condition_probability(self, period: dict[str, Any], condition: str) -> Optional[Decimal]:
        """Extract a probability for a specific condition from a forecast period."""
        if "rain" in condition or "precipitation" in condition or "precip" in condition:
            pop_value = period.get("probabilityOfPrecipitation", {}).get("value")
            if pop_value is not None:
                return Decimal(str(pop_value)) / 100

        detailed_forecast = period.get("detailedForecast", "").lower()

        if "rain" in condition and ("rain" in detailed_forecast or "showers" in detailed_forecast):
            if "likely" in detailed_forecast or "probable" in detailed_forecast:
                return Decimal("0.70")
            if "chance" in detailed_forecast:
                return Decimal("0.50")
            if "slight" in detailed_forecast:
                return Decimal("0.20")

        if "snow" in condition and "snow" in detailed_forecast:
            return Decimal("0.80") if "heavy" in detailed_forecast else Decimal("0.60")

        if ("clear" in condition or "sunny" in condition) and (
            "sunny" in detailed_forecast or "clear" in detailed_forecast
        ):
            return Decimal("0.90")

        if "temperature" in condition or "temp" in condition:
            raw_temp = period.get("temperature")
            if raw_temp is None:
                return None

            unit = str(period.get("temperatureUnit", "F"))
            expected_temp_c = to_celsius(Decimal(str(raw_temp)), unit)
            distribution = build_temperature_distribution(expected_temp_c, Decimal("2.0"))
            temp_range = extract_temperature_range(condition)
            if temp_range:
                return min(
                    Decimal("1"),
                    sum(
                        probability
                        for temp_c, probability in distribution.items()
                        if temp_range[0] <= Decimal(temp_c) <= temp_range[1]
                    ),
                )

            rounded_center = int(expected_temp_c.to_integral_value())
            return distribution.get(rounded_center, Decimal("0.20"))

        return None


async def get_weather_probability(
    location: str,
    condition: str,
    target_date: Optional[datetime] = None,
) -> Optional[WeatherProbability]:
    """Convenience wrapper for one-off NOAA lookups."""
    client = NOAAClient()
    try:
        return await client.get_weather_probability(location, condition, target_date)
    finally:
        await client.close()


def parse_weather_market(market: Market) -> Optional[dict[str, Any]]:
    """Parse a weather market into location, condition, and optional date/range."""
    question = market.question.lower()
    location_match = re.search(r"(?:in|at|for)\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,2})", market.question)
    location = location_match.group(1) if location_match else None

    if not location:
        words = market.question.split()
        location_words = []
        for word in words:
            if word and word[0].isupper() and word not in {"Will", "It", "There", "Be", "On", "In", "At", "For", "The", "A", "An"}:
                location_words.append(word.rstrip("?,"))
                if len(location_words) >= 3:
                    break
        if location_words:
            location = " ".join(location_words)

    condition = None
    condition_keywords = {
        "rain": ["rain", "precipitation", "precip", "shower"],
        "snow": ["snow", "blizzard"],
        "temperature": ["temperature", "temp", "hot", "cold", "freeze", "frost", "high", "low"],
        "tornado": ["tornado", "twister", "cyclone"],
        "hurricane": ["hurricane", "typhoon"],
        "wind": ["wind", "windy", "gust"],
        "fog": ["fog", "mist", "haze"],
        "clear": ["clear", "sunny", "sunshine"],
    }

    for cond, keywords in condition_keywords.items():
        if any(keyword in question for keyword in keywords):
            condition = cond
            break

    target_date = None
    for pattern in [
        r"on\s+([A-Z][a-z]+\s+\d{1,2},?\s+\d{4})",
        r"on\s+([A-Z][a-z]+\s+\d{1,2})",
        r"(\d{4}-\d{2}-\d{2})",
    ]:
        date_match = re.search(pattern, market.question)
        if not date_match:
            continue
        date_str = date_match.group(1)
        for fmt in ("%B %d, %Y", "%B %d", "%Y-%m-%d"):
            try:
                target_date = datetime.strptime(date_str, fmt)
                if fmt == "%B %d":
                    current_year = datetime.now(timezone.utc).year
                    target_date = target_date.replace(year=current_year)
                break
            except ValueError:
                continue
        if target_date:
            break

    if not location or not condition:
        return None

    parsed: dict[str, Any] = {
        "location": location,
        "condition": condition,
        "target_date": target_date,
    }
    temp_range = extract_temperature_range(market.question)
    if temp_range:
        parsed["temperature_range_c"] = temp_range
    return parsed
