"""
trade.py - Data model for a trade (completed or pending).

Tracks every trade the bot makes so you can review performance.
"""
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional


@dataclass
class Trade:
    """
    Represents one trade the bot made or is considering.
    
    Example:
        trade = Trade(
            market_question="Will BTC hit $100k?",
            side="BUY",
            price=0.45,
            size=20.0,
            estimated_prob=0.65,
        )
        print(trade.cost)          # $9.00
        print(trade.potential_profit)  # $11.00
    """
    market_question: str
    side: str  # "BUY" or "SELL"
    price: float
    size: float
    estimated_prob: float = 0.0
    token_id: str = ""
    order_id: str = ""
    status: str = "PENDING"  # PENDING, FILLED, CANCELLED, SIMULATED
    strategy: str = ""
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())
    
    @property
    def cost(self) -> float:
        """Total USDC cost of this trade."""
        return round(self.price * self.size, 2)
    
    @property
    def potential_profit(self) -> float:
        """Max profit if you WIN (share pays $1.00)."""
        return round((1.0 - self.price) * self.size, 2)
    
    @property
    def edge(self) -> float:
        """Your estimated edge on this trade."""
        return round(self.estimated_prob - self.price, 4)
    
    @property
    def ev_per_share(self) -> float:
        """Expected value per share."""
        p = self.estimated_prob
        return round(p * (1.0 - self.price) - (1 - p) * self.price, 4)

    def to_dict(self) -> dict:
        """Convert to dictionary for logging/saving."""
        return {
            "question": self.market_question,
            "side": self.side,
            "price": self.price,
            "size": self.size,
            "cost": self.cost,
            "potential_profit": self.potential_profit,
            "edge": self.edge,
            "ev_per_share": self.ev_per_share,
            "strategy": self.strategy,
            "status": self.status,
            "timestamp": self.timestamp,
        }
    
    def __repr__(self):
        return (f"Trade({self.side} {self.size}x @ ${self.price:.2f} "
                f"edge={self.edge:+.2%} status={self.status})")
