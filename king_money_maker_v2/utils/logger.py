"""
Structured logging with loguru.

Provides a configured logger instance for the application.
"""

import sys
from pathlib import Path
from typing import Any

from loguru import logger

from config import get_settings
from config.constants import LOG_FORMAT


def setup_logger() -> None:
    """
    Configure loguru logger for the application.

    Sets up console and file logging with appropriate formats.
    """
    # Get settings with fallback to defaults if .env is missing
    try:
        settings = get_settings()
        log_level = settings.log_level
        log_dir = settings.log_dir
    except Exception:
        # Use defaults when settings are not available
        log_level = "INFO"
        log_dir = Path("logs")

    # Remove default handler
    logger.remove()

    # Add console handler with color
    logger.add(
        sys.stdout,
        format=LOG_FORMAT,
        level=log_level,
        colorize=True,
        backtrace=True,
        diagnose=True,
    )

    # Ensure log directory exists
    try:
        log_dir.mkdir(parents=True, exist_ok=True)

        # Add file handler for all logs
        logger.add(
            log_dir / "king_money_maker_{time:YYYY-MM-DD}.log",
            format=LOG_FORMAT,
            level=log_level,
            rotation="00:00",  # New file at midnight
            retention="30 days",  # Keep logs for 30 days
            compression="zip",  # Compress old logs
            backtrace=True,
            diagnose=True,
        )

        # Add separate file for errors
        logger.add(
            log_dir / "errors_{time:YYYY-MM-DD}.log",
            format=LOG_FORMAT,
            level="ERROR",
            rotation="00:00",
            retention="90 days",
            compression="zip",
            backtrace=True,
            diagnose=True,
        )
    except Exception:
        # If file logging fails, continue with console only
        pass

    logger.info("Logger initialized")


def get_logger(name: str) -> Any:
    """
    Get a logger instance for a module.

    Args:
        name: Module name (typically __name__).

    Returns:
        Logger instance.
    """
    return logger.bind(name=name)


class TradingLogger:
    """
    Specialized logger for trading events.

    Provides structured logging for trades, signals, and portfolio events.
    """

    def __init__(self) -> None:
        """Initialize the trading logger."""
        self.logger = get_logger("trading")

    def log_signal(self, signal_data: dict[str, Any]) -> None:
        """Log a trading signal."""
        self.logger.info(
            f"SIGNAL: {signal_data.get('strategy', 'Unknown')} - "
            f"{signal_data.get('signal_type', 'N/A')} "
            f"${signal_data.get('recommended_size', 0):.2f} "
            f"@ ${signal_data.get('market_price', 0):.4f} "
            f"(Edge: {signal_data.get('edge', 0):.2%})"
        )

    def log_trade(self, trade_data: dict[str, Any]) -> None:
        """Log an executed trade."""
        self.logger.success(
            f"TRADE: {trade_data.get('side', 'N/A')} "
            f"{trade_data.get('size', 0):.4f} "
            f"@ ${trade_data.get('price', 0):.4f} "
            f"= ${trade_data.get('value', 0):.2f} "
            f"| EV: ${trade_data.get('edge', 0):.4f}"
        )

    def log_position_opened(self, position_data: dict[str, Any]) -> None:
        """Log a position opening."""
        self.logger.info(
            f"POSITION OPENED: {position_data.get('market_question', 'Unknown')} "
            f"| {position_data.get('side', 'N/A')} "
            f"{position_data.get('size', 0):.4f} @ ${position_data.get('avg_entry_price', 0):.4f}"
        )

    def log_position_closed(self, position_data: dict[str, Any]) -> None:
        """Log a position closing."""
        pnl = position_data.get('realized_pnl', 0)
        emoji = "🟢" if pnl >= 0 else "🔴"

        self.logger.info(
            f"{emoji} POSITION CLOSED: {position_data.get('market_question', 'Unknown')} "
            f"| P&L: ${pnl:+.2f}"
        )

    def log_risk_violation(self, violation: str) -> None:
        """Log a risk management violation."""
        self.logger.warning(f"RISK VIOLATION: {violation}")

    def log_api_error(self, error: str, endpoint: str = "") -> None:
        """Log an API error."""
        self.logger.error(f"API ERROR ({endpoint}): {error}")

    def log_portfolio_summary(self, metrics: dict[str, Any]) -> None:
        """Log portfolio summary."""
        self.logger.info(
            f"PORTFOLIO: Balance: ${metrics.get('balance', 0):.2f} | "
            f"P&L: ${metrics.get('total_pnl', 0):+.2f} | "
            f"Return: {metrics.get('return_pct', 0):+.2f}%"
        )


# Global logger instance - setup on first import
_logger_initialized = False


def ensure_logger_initialized() -> None:
    """Ensure logger is initialized (called automatically)."""
    global _logger_initialized
    if not _logger_initialized:
        setup_logger()
        _logger_initialized = True


# Auto-initialize on import
ensure_logger_initialized()
