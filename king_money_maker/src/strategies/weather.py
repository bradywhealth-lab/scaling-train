"""
weather.py - Weather market strategy using NOAA data.

THE EDGE:
NOAA (National Oceanic and Atmospheric Administration) publishes
highly accurate 24-48 hour weather forecasts — often 93%+ accuracy.
Many Polymarket weather bettors use casual weather apps instead.

If NOAA says 94% chance of rain and the market is priced at 70%,
that's a 24% edge. This strategy automates finding those gaps.

HOW IT WORKS:
1. Find weather-related markets on Polymarket
2. Pull the official NOAA forecast for that location/date
3. Compare NOAA probability vs. market price
4. If there's a big enough gap, flag it as a trade

⚠️ NOTE: NOAA API is free but requires registration at:
   https://www.weather.gov/documentation/services-web-api
"""
import requests
import json
import re
from loguru import logger
from .base import BaseStrategy

# NOAA API base URL (free, no API key needed for basic forecasts)
NOAA_BASE_URL = "https://api.weather.gov"


class WeatherStrategy(BaseStrategy):
    """
    Finds mispriced weather markets using official NOAA forecasts.
    
    Usage:
        strategy = WeatherStrategy(min_edge=0.10)
        weather_markets = strategy.find_weather_markets(all_markets)
        opportunities = strategy.scan(weather_markets)
    """
    
    def __init__(self, min_edge: float = 0.10):
        super().__init__(name="Weather")
        self.min_edge = min_edge
        # Cache forecasts so we don't spam NOAA
        self._forecast_cache = {}
    
    def find_weather_markets(self, markets: list) -> list:
        """
        Filter to only weather-related markets.
        
        Looks for keywords like "temperature", "rain", "snow",
        "weather", "hurricane", "degrees" in market questions.
        """
        weather_keywords = [
            "temperature", "rain", "snow", "weather", "hurricane",
            "degrees", "fahrenheit", "celsius", "storm", "wind",
            "heat", "cold", "freeze", "drought", "flood", "tornado",
        ]
        
        weather_markets = []
        for market in markets:
            question = market.get("question", "").lower()
            if any(kw in question for kw in weather_keywords):
                weather_markets.append(market)
        
        logger.info(f"[Weather] Found {len(weather_markets)} weather markets")
        return weather_markets
    
    def get_noaa_forecast(self, lat: float, lon: float) -> dict:
        """
        Fetch NOAA forecast for a specific location.
        
        Args:
            lat: Latitude (e.g., 40.7128 for NYC)
            lon: Longitude (e.g., -74.0060 for NYC)
        
        Returns:
            Dict with forecast periods and probabilities
        """
        cache_key = f"{lat:.2f},{lon:.2f}"
        if cache_key in self._forecast_cache:
            return self._forecast_cache[cache_key]
        
        try:
            # Step 1: Get the forecast office for this location
            point_url = f"{NOAA_BASE_URL}/points/{lat},{lon}"
            headers = {"User-Agent": "KingMoneyMaker/1.0 (weather-bot@example.com)"}
            point_resp = requests.get(point_url, headers=headers, timeout=10)
            point_resp.raise_for_status()
            point_data = point_resp.json()
            
            # Step 2: Get the detailed forecast
            forecast_url = point_data["properties"]["forecast"]
            forecast_resp = requests.get(forecast_url, headers=headers, timeout=10)
            forecast_resp.raise_for_status()
            forecast_data = forecast_resp.json()
            
            # Parse forecast periods
            periods = forecast_data.get("properties", {}).get("periods", [])
            result = {
                "periods": [],
                "location": point_data["properties"].get("relativeLocation", {}),
            }
            for period in periods[:7]:  # Next 7 periods (~3.5 days)
                result["periods"].append({
                    "name": period.get("name", ""),
                    "temperature": period.get("temperature", 0),
                    "temp_unit": period.get("temperatureUnit", "F"),
                    "rain_chance": period.get("probabilityOfPrecipitation", {}).get("value", 0) or 0,
                    "wind_speed": period.get("windSpeed", ""),
                    "description": period.get("detailedForecast", ""),
                })
            
            self._forecast_cache[cache_key] = result
            return result
        except requests.RequestException as e:
            logger.error(f"NOAA API error: {e}")
            return {"periods": [], "error": str(e)}
    
    def scan(self, markets: list) -> list:
        """
        Scan weather markets for mispriced opportunities.
        
        NOTE: This is a simplified version. A production bot would:
        1. Parse the specific location from the market question
        2. Parse the specific date/threshold from the question
        3. Map NOAA forecast to the exact market outcome
        4. Calculate precise probability from forecast data
        
        For now, this demonstrates the STRUCTURE. 
        You'll need to customize the parsing for each market type.
        """
        opportunities = []
        
        for market in markets:
            question = market.get("question", "")
            try:
                prices = market.get("outcomePrices", "")
                if isinstance(prices, str) and prices:
                    price_list = json.loads(prices)
                elif isinstance(prices, list):
                    price_list = prices
                else:
                    continue
                
                yes_price = float(price_list[0])
                
                # TODO: Implement location parsing from market question
                # TODO: Implement NOAA probability mapping
                # For now, log the market for manual review
                opp = {
                    "question": question,
                    "yes_price": yes_price,
                    "no_price": round(1.0 - yes_price, 4),
                    "volume": float(market.get("volume", 0)),
                    "noaa_probability": None,  # Fill in with real NOAA data
                    "edge": None,              # Calculate after NOAA lookup
                    "status": "NEEDS_REVIEW",  # Manual check needed
                    "tokens": market.get("clobTokenIds", ""),
                }
                opportunities.append(opp)
                
            except (ValueError, IndexError, TypeError, json.JSONDecodeError):
                continue
        
        logger.info(f"[Weather] Found {len(opportunities)} weather markets to review")
        self.signals = opportunities
        return opportunities
    
    def should_trade(self, signal: dict) -> bool:
        """Only trade if we have a real NOAA probability and sufficient edge."""
        edge = signal.get("edge")
        if edge is None:
            return False
        return abs(edge) >= self.min_edge
