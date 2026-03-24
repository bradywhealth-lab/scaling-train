"""
Wallet list management for copy trading.

Manages the list of wallets to copy and their metadata.
"""

import json
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, Optional

from config import get_settings
from utils.logger import get_logger

logger = get_logger(__name__)


@dataclass
class WalletMetadata:
    """Metadata for a tracked wallet."""

    address: str
    nickname: str = ""
    added_at: datetime = field(default_factory=datetime.utcnow)
    enabled: bool = True
    notes: str = ""
    tags: list[str] = field(default_factory=list)

    # Performance tracking
    total_tracked_trades: int = 0
    last_trade_time: Optional[datetime] = None

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary."""
        return {
            "address": self.address,
            "nickname": self.nickname,
            "added_at": self.added_at.isoformat(),
            "enabled": self.enabled,
            "notes": self.notes,
            "tags": self.tags,
            "total_tracked_trades": self.total_tracked_trades,
            "last_trade_time": self.last_trade_time.isoformat() if self.last_trade_time else None,
        }


class WalletManager:
    """
    Manages the list of wallets for copy trading.

    Features:
    - Add/remove wallets
    - Enable/disable specific wallets
    - Tag and categorize wallets
    - Persist wallet list to disk
    """

    def __init__(self, data_dir: Optional[Path] = None) -> None:
        """Initialize the wallet manager."""
        self.settings = get_settings()
        self.data_dir = data_dir or self.settings.data_dir
        self.data_dir.mkdir(parents=True, exist_ok=True)

        self.wallets_file = self.data_dir / "copy_wallets.json"

        self.wallets: dict[str, WalletMetadata] = {}
        self._load_wallets()

    def add_wallet(
        self,
        address: str,
        nickname: str = "",
        notes: str = "",
        tags: Optional[list[str]] = None,
    ) -> WalletMetadata:
        """
        Add a wallet to the copy list.

        Args:
            address: Wallet address.
            nickname: Optional nickname.
            notes: Optional notes about the wallet.
            tags: Optional tags for categorization.

        Returns:
            WalletMetadata for the added wallet.
        """
        address_lower = address.lower()

        if address_lower in self.wallets:
            # Update existing
            wallet = self.wallets[address_lower]
            if nickname:
                wallet.nickname = nickname
            if notes:
                wallet.notes = notes
            if tags:
                wallet.tags = tags
            wallet.enabled = True
        else:
            # Create new
            wallet = WalletMetadata(
                address=address_lower,
                nickname=nickname or address[:10],
                notes=notes,
                tags=tags or [],
            )
            self.wallets[address_lower] = wallet

        self._save_wallets()
        logger.info(f"Added wallet: {address} ({nickname})")

        return wallet

    def remove_wallet(self, address: str) -> bool:
        """
        Remove a wallet from the copy list.

        Args:
            address: Wallet address.

        Returns:
            True if wallet was removed.
        """
        address_lower = address.lower()

        if address_lower in self.wallets:
            del self.wallets[address_lower]
            self._save_wallets()
            logger.info(f"Removed wallet: {address}")
            return True

        return False

    def enable_wallet(self, address: str) -> bool:
        """Enable a wallet for copying."""
        address_lower = address.lower()

        if address_lower in self.wallets:
            self.wallets[address_lower].enabled = True
            self._save_wallets()
            return True

        return False

    def disable_wallet(self, address: str) -> bool:
        """Disable a wallet from copying."""
        address_lower = address.lower()

        if address_lower in self.wallets:
            self.wallets[address_lower].enabled = False
            self._save_wallets()
            return True

        return False

    def get_wallet(self, address: str) -> Optional[WalletMetadata]:
        """Get wallet metadata."""
        return self.wallets.get(address.lower())

    def get_enabled_wallets(self) -> list[WalletMetadata]:
        """Get list of enabled wallets."""
        return [w for w in self.wallets.values() if w.enabled]

    def get_all_wallets(self) -> list[WalletMetadata]:
        """Get all wallets."""
        return list(self.wallets.values())

    def get_wallets_by_tag(self, tag: str) -> list[WalletMetadata]:
        """Get wallets with a specific tag."""
        return [w for w in self.wallets.values() if tag in w.tags]

    def update_wallet_stats(
        self,
        address: str,
        trade_count: int = 0,
        last_trade: Optional[datetime] = None,
    ) -> None:
        """Update statistics for a wallet."""
        address_lower = address.lower()

        if address_lower in self.wallets:
            wallet = self.wallets[address_lower]
            wallet.total_tracked_trades += trade_count
            if last_trade:
                wallet.last_trade_time = last_trade

    def import_from_settings(self) -> None:
        """Import wallets from settings (COPY_WALLETS env var)."""
        wallets_from_settings = self.settings.copy_wallets

        for address in wallets_from_settings:
            if address not in self.wallets:
                self.add_wallet(address, nickname=f"From env ({address[:10]})")

        logger.info(f"Imported {len(wallets_from_settings)} wallets from settings")

    def export_to_list(self) -> list[str]:
        """Export enabled wallet addresses as a list."""
        return [w.address for w in self.get_enabled_wallets()]

    def get_summary(self) -> dict[str, Any]:
        """Get summary of wallet list."""
        enabled = self.get_enabled_wallets()

        return {
            "total_wallets": len(self.wallets),
            "enabled_wallets": len(enabled),
            "disabled_wallets": len(self.wallets) - len(enabled),
            "wallets": [
                {
                    "address": w.address,
                    "nickname": w.nickname,
                    "enabled": w.enabled,
                    "trades": w.total_tracked_trades,
                    "tags": w.tags,
                }
                for w in self.get_all_wallets()
            ],
        }

    def _load_wallets(self) -> None:
        """Load wallets from disk."""
        if not self.wallets_file.exists():
            # Try importing from settings
            self.import_from_settings()
            return

        try:
            with open(self.wallets_file) as f:
                data = json.load(f)

                for wallet_data in data:
                    wallet = WalletMetadata(
                        address=wallet_data["address"],
                        nickname=wallet_data.get("nickname", ""),
                        enabled=wallet_data.get("enabled", True),
                        notes=wallet_data.get("notes", ""),
                        tags=wallet_data.get("tags", []),
                        total_tracked_trades=wallet_data.get("total_tracked_trades", 0),
                    )

                    if wallet_data.get("added_at"):
                        try:
                            wallet.added_at = datetime.fromisoformat(wallet_data["added_at"])
                        except ValueError:
                            pass

                    if wallet_data.get("last_trade_time"):
                        try:
                            wallet.last_trade_time = datetime.fromisoformat(wallet_data["last_trade_time"])
                        except ValueError:
                            pass

                    self.wallets[wallet.address] = wallet

            logger.info(f"Loaded {len(self.wallets)} wallets from disk")

        except Exception as e:
            logger.warning(f"Failed to load wallets: {e}")
            self.import_from_settings()

    def _save_wallets(self) -> None:
        """Save wallets to disk."""
        try:
            data = [w.to_dict() for w in self.wallets.values()]

            with open(self.wallets_file, "w") as f:
                json.dump(data, f, indent=2)

        except Exception as e:
            logger.warning(f"Failed to save wallets: {e}")
