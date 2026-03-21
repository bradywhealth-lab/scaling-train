"""
Bot-wide settings. Loaded from .env file.
Think of this as the "control panel" for the bot.
"""
import os
from dotenv import load_dotenv

load_dotenv()


# --- API Connection ---
CLOB_API_URL = "https://clob.polymarket.com"
GAMMA_API_URL = "https://gamma-api.polymarket.com"
WS_URL = "wss://ws-subscriptions-clob.polymarket.com/ws/market"
CHAIN_ID = 137  # Polygon mainnet

# --- Wallet ---
PRIVATE_KEY = os.getenv("POLYMARKET_PRIVATE_KEY", "")
API_KEY = os.getenv("POLYMARKET_API_KEY", "")
API_SECRET = os.getenv("POLYMARKET_SECRET", "")
API_PASSPHRASE = os.getenv("POLYMARKET_PASSPHRASE", "")

# --- Risk Management ---
MAX_BET_SIZE = float(os.getenv("MAX_BET_SIZE", "10.00"))
MAX_DAILY_LOSS = float(os.getenv("MAX_DAILY_LOSS", "50.00"))
BANKROLL = float(os.getenv("BANKROLL", "100.00"))
KELLY_FRACTION = float(os.getenv("KELLY_FRACTION", "0.25"))
MIN_EDGE = float(os.getenv("MIN_EDGE", "0.05"))
# --- Bot Mode ---
DRY_RUN = os.getenv("DRY_RUN", "true").lower() == "true"
SCAN_INTERVAL = int(os.getenv("SCAN_INTERVAL", "60"))

# --- Logging ---
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
LOG_FILE = "logs/bot.log"
