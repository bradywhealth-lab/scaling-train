"""Trading strategies for King Money Maker v2."""

from strategies.base import BaseStrategy, StrategyResult
from strategies.arbitrage import ArbitrageStrategy
from strategies.weather import WeatherStrategy
from strategies.temperature_ladder import TemperatureLadderStrategy
from strategies.ev_scanner import EVScannerStrategy
from strategies.mean_reversion import MeanReversionStrategy

__all__ = [
    "BaseStrategy",
    "StrategyResult",
    "ArbitrageStrategy",
    "WeatherStrategy",
    "TemperatureLadderStrategy",
    "EVScannerStrategy",
    "MeanReversionStrategy",
]
