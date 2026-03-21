"""
market.py - Data model for a Polymarket market.

Think of this like a structured "form" that holds all the info
about a single prediction market in a clean, organized way.
"""
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional


@dataclass
class Market:
    """
    Represents one prediction market on Polymarket.
    
    Example:
        market = Market(
            question="Will it rain in NYC tomorrow?",
            yes_price=0.65,
            condition_id="abc123",
            volume=50000.0,
        )
        print(market.no_price)    # 0.35
        print(market.edge(0.80))  # 0.15 (you think 80%, market says 65%)
    """
    question: str
    yes_price: float
    condition_id: str = ""
    yes_token_id: str = ""
    no_token_id: str = ""
    volume: float = 0.0
    end_date: Optional[str] = None
    category: str = ""
    
    @property
    def no_price(self) -> float:
        """NO price is always 1 - YES price."""
        return round(1.0 - self.yes_price, 4)
    
    def edge(self, estimated_prob: float) -> float:
        """How much edge you have: your probability minus market price."""
        return round(estimated_prob - self.yes_price, 4)
    
    def expected_value(self, estimated_prob: float) -> float:
        """Expected profit per share if you buy YES."""
        profit_if_win = 1.0 - self.yes_price
        loss_if_lose = self.yes_price
        ev = (estimated_prob * profit_if_win) - ((1 - estimated_prob) * loss_if_lose)
        return round(ev, 4)
    
    def is_tradeable(self, min_volume=1000, min_price=0.05, max_price=0.95) -> bool:
        """Does this market pass basic filters?"""
        if self.volume < min_volume:
            return False
        if self.yes_price < min_price or self.yes_price > max_price:
            return False
        return True

    def __repr__(self):
        return (f"Market('{self.question[:50]}...' "
                f"YES=${self.yes_price:.2f} NO=${self.no_price:.2f} "
                f"vol=${self.volume:,.0f})")
