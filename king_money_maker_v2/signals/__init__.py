"""Signal sources for trading strategies."""

from signals.noaa import NOAAClient, get_weather_probability, parse_weather_market
from signals.ecmwf import ECMWFClient
from signals.crypto_listings import CryptoListingsClient
from signals.news import NewsClient, analyze_news_sentiment
from signals.odds import OddsClient, compare_odds
from signals.sports_momentum import SportsMomentumClient

__all__ = [
    "NOAAClient",
    "ECMWFClient",
    "CryptoListingsClient",
    "get_weather_probability",
    "parse_weather_market",
    "NewsClient",
    "analyze_news_sentiment",
    "OddsClient",
    "compare_odds",
    "SportsMomentumClient",
]
