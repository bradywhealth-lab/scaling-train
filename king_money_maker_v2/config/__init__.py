"""Configuration module for King Money Maker v2."""

from config.settings import Settings, get_settings
from config.constants import (
    POLYGON_CHAIN_ID,
    POLYMERCHANT_CONTRACT,
    USDC_CONTRACT,
    CLOB_API_URL,
    GAMMA_API_URL,
    WS_URL,
    PLACEHOLDER_CLOB_PER_PROMISE,
    TOKEN_SCALE,
    SIDE_BUY,
    SIDE_SELL,
)

__all__ = [
    "Settings",
    "get_settings",
    "POLYGON_CHAIN_ID",
    "POLYMERCHANT_CONTRACT",
    "USDC_CONTRACT",
    "CLOB_API_URL",
    "GAMMA_API_URL",
    "WS_URL",
    "PLACEHOLDER_CLOB_PER_PROMISE",
    "TOKEN_SCALE",
    "SIDE_BUY",
    "SIDE_SELL",
]
