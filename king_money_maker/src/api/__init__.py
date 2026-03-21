"""
Polymarket API Client - The main connection to Polymarket.
This is like the "phone line" between your bot and Polymarket's servers.
"""
import os
from loguru import logger

# We'll use the official Polymarket Python client
# Docs: https://docs.polymarket.com/developers/CLOB/introduction
try:
    from py_clob_client.client import ClobClient
    from py_clob_client.clob_types import ApiCreds
    HAS_CLOB_CLIENT = True
except ImportError:
    HAS_CLOB_CLIENT = False
    logger.warning("py-clob-client not installed. Run: pip3 install py-clob-client")

import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..'))
from config.settings import (
    CLOB_API_URL, CHAIN_ID, PRIVATE_KEY,
    API_KEY, API_SECRET, API_PASSPHRASE
)
