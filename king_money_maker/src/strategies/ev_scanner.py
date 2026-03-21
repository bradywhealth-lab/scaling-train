"""
ev_scanner.py - Expected Value market scanner.

THE CORE STRATEGY:
1. Look at every market's price (= what the crowd thinks)
2. Compare it to your OWN probability estimate
3. If your estimate is HIGHER than the price → positive EV → bet YES
4. If your estimate is LOWER than the price → positive EV → bet NO
5. Use Kelly criterion to decide how much to bet

This is the fundamental "beat the market" approach.
The hard part is step 2 — estimating probabilities better than everyone else.

For now, this scanner flags markets where the price seems extreme
(very high or very low) as potential opportunities for manual review.
"""
import json
import os
import sys
from loguru import logger

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..'))
from .base import BaseStrategy
from src.utils.kelly import kelly_bet_size
from src.utils.math_helpers import expected_value


class EVScanner(BaseStrategy):
    """
    Scans markets and calculates expected value for each.
    
    Currently uses a simple "extreme price" heuristic:
    - Markets priced 5-15%  → likely undervalued YES (things happen more than 10%)
    - Markets priced 85-95% → likely overvalued YES (upsets happen more than 5%)
    
    TODO: Replace with real probability models (NOAA, polls, NLP, etc.)
    """
    
    def __init__(self, min_edge: float = 0.05, bankroll: float = 100.0,
                 kelly_fraction: float = 0.25):
        super().__init__(name="EV_Scanner")
        self.min_edge = min_edge
        self.bankroll = bankroll
        self.kelly_fraction = kelly_fraction
    
    def estimate_probability(self, market: dict) -> float:
        """
        Estimate the TRUE probability of a market.
        
        ⚠️ THIS IS THE MOST IMPORTANT FUNCTION IN THE ENTIRE BOT.
        Right now it's a simple placeholder. The real edge comes from
        replacing this with actual data sources:
        - Weather: NOAA forecasts
        - Crypto: on-chain metrics, exchange data
        - Politics: polling aggregators
        - Sports: statistical models
        
        For now, returns None (meaning "I don't know") for most markets.
        Override this method with real models to make the bot profitable.
        """
        # Placeholder: return None if we don't have a model for this market
        # The scan() method will skip markets where we return None
        return None
    
    def scan(self, markets: list) -> list:
        """
        Scan all markets and find positive-EV opportunities.
        """
        opportunities = []
        
        for market in markets:
            try:
                prices = market.get("outcomePrices", "")
                if isinstance(prices, str) and prices:
                    price_list = json.loads(prices)
                elif isinstance(prices, list):
                    price_list = prices
                else:
                    continue
                
                yes_price = float(price_list[0])
                question = market.get("question", "Unknown")
                volume = float(market.get("volume", 0))

                # Skip low-liquidity or near-resolved markets
                if volume < 1000 or yes_price < 0.05 or yes_price > 0.95:
                    continue
                
                # Try to estimate true probability
                est_prob = self.estimate_probability(market)
                if est_prob is None:
                    continue
                
                # Calculate expected value
                ev = expected_value(est_prob, yes_price)
                edge = est_prob - yes_price
                
                # Only flag if edge exceeds minimum
                if abs(edge) >= self.min_edge and ev > 0:
                    # Calculate Kelly bet size
                    kelly = kelly_bet_size(
                        est_prob, yes_price, self.bankroll, self.kelly_fraction
                    )
                    
                    opp = {
                        "question": question,
                        "yes_price": yes_price,
                        "estimated_prob": round(est_prob, 4),
                        "edge": round(edge, 4),
                        "ev_per_share": round(ev, 4),
                        "kelly_bet": kelly["bet_size"],
                        "kelly_fraction": kelly["fraction"],
                        "volume": volume,
                        "tokens": market.get("clobTokenIds", ""),
                    }
                    opportunities.append(opp)
                    self.log_signal({
                        "question": question,
                        "edge": edge,
                        "ev": ev,
                    })
            except (ValueError, IndexError, TypeError, json.JSONDecodeError):
                continue
        
        # Sort by EV (best opportunities first)
        opportunities.sort(key=lambda x: x["ev_per_share"], reverse=True)
        logger.info(f"[EV Scanner] Found {len(opportunities)} +EV opportunities")
        self.signals = opportunities
        return opportunities
    
    def should_trade(self, signal: dict) -> bool:
        """Trade if edge exceeds minimum and Kelly says to bet."""
        return (signal.get("edge", 0) >= self.min_edge and
                signal.get("kelly_bet", 0) > 0)
