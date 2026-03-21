"""
base.py - Base strategy template.

Every trading strategy inherits from this.
Think of it like a blueprint — it defines what every strategy MUST do,
but the specific logic is filled in by each strategy.
"""
from abc import ABC, abstractmethod
from loguru import logger


class BaseStrategy(ABC):
    """
    Template for all trading strategies.
    
    To create a new strategy:
    1. Create a new file in strategies/
    2. Make a class that inherits from BaseStrategy
    3. Fill in the scan() and should_trade() methods
    """
    
    def __init__(self, name: str = "unnamed"):
        self.name = name
        self.signals = []  # List of trade opportunities found
    
    @abstractmethod
    def scan(self, markets: list) -> list:
        """
        Scan markets for opportunities.
        
        Args:
            markets: List of market dicts from the API
            
        Returns:
            List of "signals" — markets where we might want to trade
        """
        pass
    
    @abstractmethod
    def should_trade(self, signal: dict) -> bool:
        """
        Final check: should we actually place this trade?
        
        Args:
            signal: A trade opportunity from scan()
            
        Returns:
            True if we should trade, False if we should skip
        """
        pass
    
    def log_signal(self, signal: dict):
        """Log a trading signal for review."""
        logger.info(f"[{self.name}] Signal: {signal.get('question', 'Unknown')[:60]} "
                     f"| edge={signal.get('edge', 0):.2%} "
                     f"| ev={signal.get('ev', 0):.4f}")
