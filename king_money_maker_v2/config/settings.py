"""
Settings management using pydantic-settings.

Loads configuration from environment variables and .env file.
All settings are validated at startup.
"""

import os
from decimal import Decimal
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """
    Application settings loaded from environment variables.

    All values are validated and converted to appropriate types.
    Raises ValidationError if any required value is missing or invalid.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_nested_delimiter="__",
        case_sensitive=False,
        extra="ignore",
    )

    # ============= Mode =============
    mode: Literal["autonomous", "copy", "both"] = Field(
        default="autonomous",
        description="Trading mode: autonomous, copy trading, or both",
    )

    # ============= Polymarket Wallet =============
    polymarket_private_key: str = Field(
        default="",
        description="Private key for Polymarket wallet (without 0x prefix)",
    )

    polymarket_api_key: str = Field(
        default="",
        description="CLOB API key (auto-generated from private key if blank)",
    )

    polymarket_secret: str = Field(
        default="",
        description="CLOB API secret (auto-generated from private key if blank)",
    )

    polymarket_passphrase: str = Field(
        default="",
        description="CLOB API passphrase (auto-generated from private key if blank)",
    )

    # ============= Risk Management =============
    bankroll: Decimal = Field(
        default=Decimal("100.00"),
        gt=0,
        description="Total trading bankroll in USDC",
    )

    max_bet_size: Decimal = Field(
        default=Decimal("10.00"),
        gt=0,
        description="Maximum single bet size in USDC",
    )

    max_daily_loss: Decimal = Field(
        default=Decimal("25.00"),
        gt=0,
        description="Maximum daily loss limit in USDC",
    )

    max_positions: int = Field(
        default=10,
        gt=0,
        le=100,
        description="Maximum number of concurrent open positions",
    )

    kelly_fraction: Decimal = Field(
        default=Decimal("0.25"),
        gt=0,
        le=1,
        description="Kelly fraction (1=full, 0.5=half, 0.25=quarter)",
    )

    min_edge: Decimal = Field(
        default=Decimal("0.05"),
        gt=0,
        description="Minimum edge (EV) required to place a bet",
    )

    # ============= Autonomous Settings =============
    scan_interval: int = Field(
        default=60,
        gt=0,
        description="Market scan interval in seconds",
    )

    strategies: list[str] | str = Field(
        default="arbitrage,weather,ev_scanner",
        description="Comma-separated list of strategies to run",
    )

    # ============= Copy Trading Settings =============
    copy_wallets: str = Field(
        default="",
        description="Comma-separated list of wallet addresses to copy",
    )

    copy_sizing: Literal["fixed", "exact", "percent", "portfolio", "kelly"] = Field(
        default="fixed",
        description="Copy trade sizing mode",
    )

    copy_amount: Decimal = Field(
        default=Decimal("5.00"),
        gt=0,
        description="Fixed amount for copy trades (when sizing=fixed)",
    )

    copy_percent: Decimal = Field(
        default=Decimal("100.00"),
        gt=0,
        le=100,
        description="Percentage of original trade size (when sizing=percent)",
    )

    copy_follow_buys: bool = Field(
        default=True,
        description="Whether to follow buy orders from copied wallets",
    )

    copy_follow_sells: bool = Field(
        default=True,
        description="Whether to follow sell orders from copied wallets",
    )

    copy_max_per_market: Decimal = Field(
        default=Decimal("25.00"),
        gt=0,
        description="Maximum total position size per market in copy trading",
    )

    # ============= Dry Run =============
    dry_run: bool = Field(
        default=True,
        description="Run in paper trading mode (no real trades)",
    )

    # ============= Notifications =============
    telegram_bot_token: str = Field(
        default="",
        description="Telegram bot token for notifications (optional)",
    )

    telegram_chat_id: str = Field(
        default="",
        description="Telegram chat ID for notifications (optional)",
    )

    discord_webhook_url: str = Field(
        default="",
        description="Discord webhook URL for #trading-bot notifications (optional)",
    )

    # ============= Logging =============
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = Field(
        default="INFO",
        description="Logging level",
    )

    # ============= Project Paths =============
    @property
    def project_root(self) -> Path:
        """Get the project root directory."""
        return Path(__file__).parent.parent

    @property
    def log_dir(self) -> Path:
        """Get the log directory."""
        return self.project_root / "logs"

    @property
    def data_dir(self) -> Path:
        """Get the data directory for persistent storage."""
        return self.project_root / "data"

    @field_validator("polymarket_private_key")
    @classmethod
    def normalize_private_key(cls, v: str) -> str:
        """Remove 0x prefix from private key if present."""
        if not v:
            return v
        if v.startswith("0x") or v.startswith("0X"):
            return v[2:]
        return v

    @field_validator("copy_wallets")
    @classmethod
    def parse_copy_wallets(cls, v: str) -> list[str]:
        """Parse comma-separated wallet addresses."""
        if not v.strip():
            return []
        wallets = [w.strip() for w in v.split(",")]
        # Validate ETH address format
        for wallet in wallets:
            if not wallet.startswith("0x") or len(wallet) != 42:
                raise ValueError(f"Invalid wallet address: {wallet}")
        return wallets

    @field_validator("strategies")
    @classmethod
    def parse_strategies(cls, v: str) -> list[str]:
        """Parse comma-separated strategy list."""
        if not v.strip():
            return []
        return [s.strip() for s in v.split(",") if s.strip()]

    def get_strategy_list(self) -> list[str]:
        """Get list of enabled strategies."""
        if isinstance(self.strategies, list):
            return self.strategies
        return self.parse_strategies(self.strategies)

    def should_run_strategy(self, strategy_name: str) -> bool:
        """Check if a strategy should be enabled."""
        return strategy_name in self.get_strategy_list()


# Global settings instance
_settings: Settings | None = None


def get_settings() -> Settings:
    """
    Get the global settings instance.

    Creates the instance on first call and caches it.
    """
    global _settings
    if _settings is None:
        _settings = Settings()
    return _settings


def reload_settings() -> Settings:
    """
    Reload settings from environment.

    Useful for testing or when environment changes.
    """
    global _settings
    _settings = Settings()
    return _settings
