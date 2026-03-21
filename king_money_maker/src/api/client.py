"""
Polymarket API Client - The main connection to Polymarket.

WHAT THIS DOES:
- Connects your bot to Polymarket's servers
- Handles authentication (proving you own your wallet)
- Provides methods to read markets and place trades

SIMPLE ANALOGY:
Think of this like logging into your bank app.
You need your password (private key) to get in,
then you can check balances and make transfers.
"""
import os
import sys
from loguru import logger

try:
    from py_clob_client.client import ClobClient
    from py_clob_client.clob_types import ApiCreds
    HAS_CLOB_CLIENT = True
except ImportError:
    HAS_CLOB_CLIENT = False
    logger.warning("py-clob-client not installed.")

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..'))
from config.settings import (
    CLOB_API_URL, CHAIN_ID, PRIVATE_KEY,
    API_KEY, API_SECRET, API_PASSPHRASE
)


class PolymarketClient:
    """
    Main client for talking to Polymarket.
    
    Usage:
        client = PolymarketClient()
        client.connect()
        markets = client.get_markets()
    """
    
    def __init__(self):
        self.client = None
        self.is_connected = False
        self.api_creds = None
    
    def connect(self):
        """
        Connect to Polymarket's API.
        Call this first before doing anything else.
        """
        if not HAS_CLOB_CLIENT:
            raise ImportError("py-clob-client required. Run: pip3 install py-clob-client")
        
        if not PRIVATE_KEY or PRIVATE_KEY == "0xYOUR_PRIVATE_KEY_HERE":
            raise ValueError("No wallet key found! Copy .env.example to .env and add your key.")
        
        try:
            self.client = ClobClient(CLOB_API_URL, key=PRIVATE_KEY, chain_id=CHAIN_ID)
            
            if API_KEY and API_SECRET and API_PASSPHRASE:
                self.api_creds = ApiCreds(
                    api_key=API_KEY, api_secret=API_SECRET, api_passphrase=API_PASSPHRASE
                )
            else:
                # Auto-generate credentials from your wallet
                self.api_creds = self.client.create_or_derive_api_creds()
                logger.info("Generated new API creds. Save these to your .env file:")
                logger.info(f"  POLYMARKET_API_KEY={self.api_creds.api_key}")
                logger.info(f"  POLYMARKET_SECRET={self.api_creds.api_secret}")
                logger.info(f"  POLYMARKET_PASSPHRASE={self.api_creds.api_passphrase}")
            
            self.client.set_api_creds(self.api_creds)
            self.is_connected = True
            logger.success("Connected to Polymarket!")
            return True
        except Exception as e:
            logger.error(f"Failed to connect: {e}")
            self.is_connected = False
            return False
    
    def get_markets(self, limit=100, active_only=True):
        """Fetch available markets from Polymarket."""
        if not self.is_connected:
            logger.error("Not connected. Call connect() first.")
            return []
        try:
            markets = self.client.get_markets()
            if active_only:
                markets = [m for m in markets if m.get("active", False)]
            return markets[:limit]
        except Exception as e:
            logger.error(f"Error fetching markets: {e}")
            return []
    
    def get_order_book(self, token_id):
        """Get the order book (all buy/sell offers) for a market."""
        if not self.is_connected:
            return None
        try:
            return self.client.get_order_book(token_id)
        except Exception as e:
            logger.error(f"Error fetching order book: {e}")
            return None
