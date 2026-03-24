"""Copy trading module for following sharp wallets."""

from copy_trading.monitor import WalletMonitor
from copy_trading.tracker import WalletTracker
from copy_trading.copier import TradeCopier
from copy_trading.wallets import WalletManager

__all__ = [
    "WalletMonitor",
    "WalletTracker",
    "TradeCopier",
    "WalletManager",
]
