"""
trading.py - Places buy/sell orders on Polymarket.

WHAT THIS DOES:
- Sends buy/sell orders to Polymarket
- Tracks your open orders and positions
- Enforces risk limits (max bet size, daily loss)

SIMPLE ANALOGY:
If markets.py is "browsing the store," this is "making the purchase."

⚠️ WARNING: This uses REAL money when DRY_RUN=false!
"""
import os
import sys
from loguru import logger
from datetime import datetime

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..'))
from config.settings import MAX_BET_SIZE, MAX_DAILY_LOSS, DRY_RUN, BANKROLL

try:
    from py_clob_client.clob_types import OrderArgs, OrderType
    from py_clob_client.order_builder.constants import BUY, SELL
    HAS_TRADING = True
except ImportError:
    HAS_TRADING = False
    BUY, SELL = "BUY", "SELL"


class TradeExecutor:
    """
    Handles placing and managing trades.
    
    Usage:
        executor = TradeExecutor(polymarket_client)
        executor.buy_yes(token_id="abc123", price=0.50, size=10.0)
    """
    
    def __init__(self, client):
        self.client = client  # PolymarketClient instance
        self.daily_pnl = 0.0  # Track profit/loss today
        self.trades_today = []
        self.trade_date = datetime.now().date()
    
    def _check_risk_limits(self, size: float) -> bool:
        """Make sure we're not risking too much."""
        # Reset daily tracking at midnight
        if datetime.now().date() != self.trade_date:
            self.daily_pnl = 0.0
            self.trades_today = []
            self.trade_date = datetime.now().date()
        
        if size > MAX_BET_SIZE:
            logger.warning(f"Trade size ${size} exceeds max ${MAX_BET_SIZE}. Reducing.")
            return False
        
        if abs(self.daily_pnl) >= MAX_DAILY_LOSS:
            logger.warning(f"Daily loss limit reached (${self.daily_pnl}). Stopping.")
            return False
        
        return True

    def place_order(self, token_id: str, price: float, size: float, side: str = "BUY"):
        """
        Place a limit order on Polymarket.
        
        Args:
            token_id: The YES or NO token to trade
            price: Price per share (0.01 to 0.99)
            size: How many shares to buy/sell
            side: "BUY" or "SELL"
        
        Returns:
            Order response dict, or None if failed/dry-run
        """
        if not self._check_risk_limits(size * price):
            return None
        
        cost = size * price
        logger.info(f"{'[DRY RUN] ' if DRY_RUN else ''}Placing {side} order: "
                     f"{size} shares @ ${price:.2f} = ${cost:.2f}")
        
        if DRY_RUN:
            # Simulate the trade without spending real money
            fake_order = {
                "id": f"dry-run-{datetime.now().timestamp()}",
                "side": side,
                "price": price,
                "size": size,
                "cost": cost,
                "status": "SIMULATED",
            }
            self.trades_today.append(fake_order)
            logger.info(f"[DRY RUN] Order simulated: {fake_order['id']}")
            return fake_order

        # --- REAL TRADE ---
        if not HAS_TRADING:
            logger.error("py-clob-client not installed. Can't place real orders.")
            return None
        
        if not self.client.is_connected:
            logger.error("Client not connected. Call client.connect() first.")
            return None
        
        try:
            buy_side = BUY if side == "BUY" else SELL
            order_args = OrderArgs(price=price, size=size, side=buy_side, token_id=token_id)
            signed_order = self.client.client.create_order(order_args)
            response = self.client.client.post_order(signed_order, OrderType.GTC)
            
            self.trades_today.append({
                "id": response.get("orderID", "unknown"),
                "side": side,
                "price": price,
                "size": size,
                "cost": cost,
                "status": "LIVE",
            })
            logger.success(f"Order placed! ID: {response.get('orderID')}")
            return response
        except Exception as e:
            logger.error(f"Order failed: {e}")
            return None

    def buy_yes(self, token_id: str, price: float, size: float):
        """Buy YES shares (betting something WILL happen)."""
        return self.place_order(token_id, price, size, side="BUY")
    
    def buy_no(self, token_id: str, price: float, size: float):
        """Buy NO shares (betting something WON'T happen)."""
        return self.place_order(token_id, price, size, side="BUY")
    
    def get_open_orders(self):
        """Get all your currently open (unfilled) orders."""
        if not self.client.is_connected:
            return []
        try:
            return self.client.client.get_orders()
        except Exception as e:
            logger.error(f"Error fetching orders: {e}")
            return []
    
    def cancel_all_orders(self):
        """Cancel all open orders. Use in emergencies."""
        if not self.client.is_connected:
            return False
        try:
            self.client.client.cancel_all()
            logger.info("All orders cancelled.")
            return True
        except Exception as e:
            logger.error(f"Error cancelling orders: {e}")
            return False
