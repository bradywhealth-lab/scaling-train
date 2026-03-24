"""
ECMWF open-data client for temperature probability distributions.

Primary source:
- https://data.ecmwf.int/forecasts/
- https://data.ecmwf.int/forecasts/latest/

The official ECMWF open-data feed publishes GRIB2 plus `.index` metadata.
This client uses the official run/index layout for discovery. When a local
GRIB decoder is unavailable, it falls back to Open-Meteo's ECMWF-backed feed
to keep probabilistic temperature estimates available.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from importlib.util import find_spec
from typing import Any

try:
    import aiohttp
except ImportError:  # pragma: no cover - exercised indirectly in environments without aiohttp
    aiohttp = None

from signals.noaa import (
    CITY_COORDINATES,
    WeatherProbability,
    build_temperature_distribution,
    normalize_location,
)
from utils.logger import get_logger

logger = get_logger(__name__)

ECMWF_BASE_URL = "https://data.ecmwf.int/forecasts"
ECMWF_LATEST_URL = f"{ECMWF_BASE_URL}/latest"
OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"


class ECMWFClient:
    """Async ECMWF temperature client."""

    def __init__(self) -> None:
        self._session: aiohttp.ClientSession | None = None

    async def close(self) -> None:
        if self._session:
            await self._session.close()
            self._session = None

    async def _get_session(self) -> aiohttp.ClientSession:
        if aiohttp is None:
            raise RuntimeError("aiohttp is required for ECMWFClient")
        if self._session is None:
            timeout = aiohttp.ClientTimeout(total=30)
            self._session = aiohttp.ClientSession(
                timeout=timeout,
                headers={"User-Agent": "KingMoneyMaker/2.0"},
            )
        return self._session

    async def get_temperature_distribution(
        self,
        location: str,
        target_date: datetime | None = None,
    ) -> WeatherProbability | None:
        """Get ECMWF-backed temperature probabilities for a city/date."""
        coordinates = self._get_coordinates(location)
        if not coordinates:
            logger.warning(f"ECMWF does not recognize city coordinates for {location}")
            return None

        try:
            official_probability = await self._get_official_open_data_distribution(
                location=location,
                latitude=coordinates[0],
                longitude=coordinates[1],
                target_date=target_date,
            )
            if official_probability is not None:
                return official_probability
        except Exception as exc:
            logger.warning(f"ECMWF official open-data lookup failed for {location}: {exc}")

        try:
            return await self._get_open_meteo_distribution(
                location=location,
                latitude=coordinates[0],
                longitude=coordinates[1],
                target_date=target_date,
            )
        except Exception as exc:
            logger.warning(f"ECMWF fallback forecast failed for {location}: {exc}")
            return None

    async def get_temperature_range_probability(
        self,
        location: str,
        min_temp_c: Decimal,
        max_temp_c: Decimal,
        target_date: datetime | None = None,
    ) -> WeatherProbability | None:
        """Get the probability that temperature falls within a range."""
        distribution = await self.get_temperature_distribution(location, target_date)
        if distribution is None:
            return None
        distribution.probability = distribution.probability_between(min_temp_c, max_temp_c)
        distribution.condition = f"temperature between {min_temp_c}C and {max_temp_c}C"
        return distribution

    def _get_coordinates(self, location: str) -> tuple[float, float] | None:
        normalized = normalize_location(location)
        for city, coordinates in CITY_COORDINATES.items():
            if city in normalized:
                return coordinates
        return None

    async def _get_official_open_data_distribution(
        self,
        location: str,
        latitude: float,
        longitude: float,
        target_date: datetime | None,
    ) -> WeatherProbability | None:
        """Use ECMWF's official latest run and `.index` files when decoding is available."""
        run_metadata = await self._get_latest_run_metadata(target_date)
        if run_metadata is None:
            return None

        if not find_spec("eccodes"):
            logger.info("ECMWF open data located, but eccodes is unavailable; using fallback decoder path")
            return None

        step_hours = run_metadata["step_hours"]
        timestamp = run_metadata["timestamp"]
        forecast_time = timestamp + timedelta(hours=step_hours)
        sigma_c = Decimal("1.6") + (Decimal(step_hours) / Decimal("96")) * Decimal("1.2")

        # The open-data fetch path is intentionally explicit even though decoding
        # requires an optional dependency.
        session = await self._get_session()
        async with session.get(run_metadata["index_url"]) as response:
            response.raise_for_status()
            index_lines = await response.text()

        match_line = None
        for line in index_lines.splitlines():
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                continue
            if record.get("param") == "2t":
                match_line = record
                break

        if not match_line:
            return None

        start = int(match_line["_offset"])
        end = start + int(match_line["_length"]) - 1
        async with session.get(run_metadata["grib_url"], headers={"Range": f"bytes={start}-{end}"}) as response:
            response.raise_for_status()
            grib_bytes = await response.read()

        expected_temp_c = await self._decode_temperature_with_eccodes(grib_bytes, latitude, longitude)
        if expected_temp_c is None:
            return None

        distribution = build_temperature_distribution(expected_temp_c, sigma_c)
        return WeatherProbability(
            probability=max(distribution.values()),
            condition="temperature",
            confidence=self._confidence_for_step(step_hours),
            forecast_time=forecast_time,
            location=location,
            distribution=distribution,
            expected_temperature_c=expected_temp_c,
            temperature_unit="C",
            source="ECMWF",
        )

    async def _get_latest_run_metadata(self, target_date: datetime | None) -> dict[str, Any] | None:
        """Inspect the latest ECMWF directory listing and choose the right forecast step."""
        session = await self._get_session()
        async with session.get(f"{ECMWF_LATEST_URL}/") as response:
            response.raise_for_status()
            html = await response.text()

        href_matches = re.findall(r'href="([^"]+-(\d+)h-enfo-ef\.index)"', html)
        if not href_matches:
            return None

        now = datetime.now(timezone.utc)
        desired_step = self._target_step_hours(target_date or now)
        best_name, best_step = min(
            ((name, int(step)) for name, step in href_matches if 24 <= int(step) <= 120),
            key=lambda item: abs(item[1] - desired_step),
            default=(None, None),
        )
        if not best_name or best_step is None:
            return None

        filename_match = re.match(r"(\d{8})(\d{2})0000-\d+h-enfo-ef\.index", best_name)
        if not filename_match:
            return None

        timestamp = datetime.strptime(
            f"{filename_match.group(1)}{filename_match.group(2)}",
            "%Y%m%d%H",
        ).replace(tzinfo=timezone.utc)

        return {
            "index_url": f"{ECMWF_LATEST_URL}/{best_name}",
            "grib_url": f"{ECMWF_LATEST_URL}/{best_name.replace('.index', '.grib2')}",
            "step_hours": best_step,
            "timestamp": timestamp,
        }

    async def _decode_temperature_with_eccodes(
        self,
        grib_bytes: bytes,
        latitude: float,
        longitude: float,
    ) -> Decimal | None:
        """Decode a 2m-temperature GRIB field using eccodes when installed."""
        import eccodes  # type: ignore

        handle = None
        try:
            handle = eccodes.codes_grib_new_from_message(grib_bytes)
            values = eccodes.codes_get_array(handle, "values")
            lats = eccodes.codes_get_array(handle, "latitudes")
            lons = eccodes.codes_get_array(handle, "longitudes")
            nearest_index = min(
                range(len(values)),
                key=lambda idx: abs(lats[idx] - latitude) + abs(lons[idx] - longitude),
            )
            kelvin = Decimal(str(values[nearest_index]))
            return kelvin - Decimal("273.15")
        except Exception as exc:
            logger.warning(f"Failed to decode ECMWF GRIB payload with eccodes: {exc}")
            return None
        finally:
            if handle is not None:
                eccodes.codes_release(handle)

    async def _get_open_meteo_distribution(
        self,
        location: str,
        latitude: float,
        longitude: float,
        target_date: datetime | None,
    ) -> WeatherProbability | None:
        """
        Fallback ECMWF-backed temperature estimate via Open-Meteo.

        Open-Meteo exposes ECMWF IFS hourly temperatures and keeps the live bot
        functional when official GRIB decoding is unavailable locally.
        """
        session = await self._get_session()
        params = {
            "latitude": latitude,
            "longitude": longitude,
            "hourly": "temperature_2m",
            "forecast_days": 5,
            "models": "ecmwf_ifs025",
            "temperature_unit": "celsius",
            "timezone": "UTC",
        }
        async with session.get(OPEN_METEO_URL, params=params) as response:
            response.raise_for_status()
            data = await response.json()

        hourly = data.get("hourly", {})
        times = hourly.get("time", [])
        temps = hourly.get("temperature_2m", [])
        if not times or not temps:
            return None

        target = target_date.astimezone(timezone.utc) if target_date else datetime.now(timezone.utc) + timedelta(days=3)
        best_index = min(
            range(len(times)),
            key=lambda idx: abs(datetime.fromisoformat(times[idx]).replace(tzinfo=timezone.utc) - target),
        )
        forecast_time = datetime.fromisoformat(times[best_index]).replace(tzinfo=timezone.utc)
        expected_temp_c = Decimal(str(temps[best_index]))
        horizon_hours = max(
            Decimal("0"),
            Decimal(str((forecast_time - datetime.now(timezone.utc)).total_seconds() / 3600)),
        )
        sigma_c = Decimal("1.6") + (horizon_hours / Decimal("96")) * Decimal("1.4")
        distribution = build_temperature_distribution(expected_temp_c, sigma_c)

        return WeatherProbability(
            probability=max(distribution.values()),
            condition="temperature",
            confidence=self._confidence_for_step(int(horizon_hours)),
            forecast_time=forecast_time,
            location=location,
            distribution=distribution,
            expected_temperature_c=expected_temp_c,
            temperature_unit="C",
            source="ECMWF",
        )

    def _target_step_hours(self, target_date: datetime) -> int:
        """Map a target date to a supported ECMWF open-data lead time."""
        hours = max(24, min(120, int((target_date - datetime.now(timezone.utc)).total_seconds() / 3600)))
        if hours <= 144:
            return max(24, (hours // 3) * 3)
        return max(24, (hours // 6) * 6)

    def _confidence_for_step(self, step_hours: int) -> Decimal:
        """Confidence profile for ECMWF medium-range temperature forecasts."""
        if 72 <= step_hours <= 120:
            return Decimal("0.90")
        if step_hours < 72:
            return Decimal("0.86")
        return Decimal("0.82")
