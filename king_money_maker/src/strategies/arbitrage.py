"""
arbitrage.py - Cross-market arbitrage scanner.

WHAT IS ARBITRAGE?
Guaranteed profit with zero risk. Sounds too good to be true,
but it happens when markets misprice things.

HOW IT WORKS ON POLYMARKET:
Every market has YES + NO shares. Together they MUST equal $1.00.
If YES asks = $0.45 and NO asks = $0.50, total = $0.95.
Buy BOTH for $0.95. One MUST pay $1.00. Profit = $0.05 guaranteed.

WHY IT EXISTS:
- Different traders set prices independently
- Brief moments of imbalance happen constantly
- Bots snap these up in seconds (that's what this does)
"""
import json
from loguru import logger
from .base import BaseStrategy


class ArbitrageStrategy(BaseStrategy):
    """Scans for YES + NO price combos that total less than $1.00."""
    
    def __init__(self, min_profit_pct: float = 0.5):
        super().__init__(name="Arbitrage")
        # Minimum profit to bother (0.5% covers gas fees)
        self.min_profit_pct = min_profit_pct

    def scan(self, markets: list) -> list:
        """
        Check every market for arbitrage opportunities.
        
        Returns list of arb opportunities with guaranteed profit info.
        """
        opportunities = []
        
        for market in markets:
            try:
                # Get YES and NO prices
                prices = market.get("outcomePrices", "")
                if isinstance(prices, str) and prices:
                    price_list = json.loads(prices)
                elif isinstance(prices, list):
                    price_list = prices
                else:
                    continue
                
                yes_price = float(price_list[0])
                no_price = float(price_list[1]) if len(price_list) > 1 else (1.0 - yes_price)
                
                # Check for arbitrage: total cost < $1.00
                total_cost = yes_price + no_price
                profit = 1.0 - total_cost
                profit_pct = (profit / total_cost * 100) if total_cost > 0 else 0

                if profit_pct >= self.min_profit_pct:
                    opp = {
                        "question": market.get("question", "Unknown"),
                        "yes_price": yes_price,
                        "no_price": no_price,
                        "total_cost": round(total_cost, 4),
                        "guaranteed_profit": round(profit, 4),
                        "profit_pct": round(profit_pct, 2),
                        "tokens": market.get("clobTokenIds", ""),
                        "condition_id": market.get("conditionId", ""),
                    }
                    opportunities.append(opp)
                    self.log_signal({
                        "question": opp["question"],
                        "edge": profit_pct / 100,
                        "ev": profit,
                    })
            except (ValueError, IndexError, TypeError, json.JSONDecodeError):
                continue
        
        logger.info(f"[Arbitrage] Found {len(opportunities)} opportunities")
        self.signals = opportunities
        return opportunities
    
    def should_trade(self, signal: dict) -> bool:
        """Arbs are always worth taking if profit > min threshold."""
        return signal.get("profit_pct", 0) >= self.min_profit_pct
