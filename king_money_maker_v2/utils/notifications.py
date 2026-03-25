"""
Notification utilities for Telegram and Discord.

Sends alerts for important trading events.
"""

import asyncio
from decimal import Decimal
from typing import Any, Optional

import httpx

from config import get_settings
from notifications.discord import send_bot_status, send_signal as send_discord_signal, send_trade_executed
from utils.logger import get_logger

logger = get_logger(__name__)


class NotificationManager:
    """
    Manages notifications via Telegram and Discord.

    Features:
    - Telegram bot notifications
    - Discord webhook notifications
    - Trade execution alerts
    - Risk limit warnings
    - Portfolio summaries
    """

    def __init__(self) -> None:
        """Initialize the notification manager."""
        self.settings = get_settings()
        self._telegram_client: Optional[httpx.AsyncClient] = None
        self._discord_client: Optional[httpx.AsyncClient] = None
        self.enabled = bool(
            self.settings.telegram_bot_token and self.settings.telegram_chat_id
        )
        self.discord_enabled = bool(self.settings.discord_webhook_url)

    @property
    def telegram_client(self) -> httpx.AsyncClient:
        """Get or create HTTP client for Telegram."""
        if self._telegram_client is None:
            self._telegram_client = httpx.AsyncClient(timeout=10.0)
        return self._telegram_client

    @property
    def discord_client(self) -> httpx.AsyncClient:
        """Get or create HTTP client for Discord."""
        if self._discord_client is None:
            self._discord_client = httpx.AsyncClient(timeout=10.0)
        return self._discord_client

    async def send_discord(self, message: str) -> bool:
        """
        Send a message via Discord webhook.

        Args:
            message: Message text to send.

        Returns:
            True if message sent successfully.
        """
        if not self.discord_enabled:
            return False

        url = self.settings.discord_webhook_url
        if not url:
            return False

        try:
            response = await self.discord_client.post(
                url,
                json={"content": message},
            )
            response.raise_for_status()
            return True
        except Exception as e:
            logger.warning(f"Failed to send Discord message: {e}")
            return False

    async def close(self) -> None:
        """Close the HTTP client."""
        if self._telegram_client:
            await self._telegram_client.aclose()
            self._telegram_client = None
        if self._discord_client:
            await self._discord_client.aclose()
            self._discord_client = None

    async def send_telegram(self, message: str) -> bool:
        """
        Send a message via Telegram bot.

        Args:
            message: Message text to send.

        Returns:
            True if message sent successfully.
        """
        if not self.enabled:
            return False

        token = self.settings.telegram_bot_token
        chat_id = self.settings.telegram_chat_id

        if not token or not chat_id:
            logger.debug("Telegram credentials not configured")
            return False

        url = f"https://api.telegram.org/bot{token}/sendMessage"

        try:
            response = await self.telegram_client.post(
                url,
                json={
                    "chat_id": chat_id,
                    "text": message,
                    "parse_mode": "HTML",
                },
            )
            response.raise_for_status()
            return True
        except Exception as e:
            logger.warning(f"Failed to send Telegram message: {e}")
            return False

    def send_telegram_sync(self, message: str) -> bool:
        """
        Send a Telegram message synchronously.

        Args:
            message: Message text to send.

        Returns:
            True if message sent successfully.
        """
        try:
            return asyncio.run(self.send_telegram(message))
        except Exception as e:
            logger.warning(f"Failed to send Telegram message: {e}")
            return False


# Global notification manager
_notification_manager: Optional[NotificationManager] = None


def get_notification_manager() -> NotificationManager:
    """Get the global notification manager instance."""
    global _notification_manager
    if _notification_manager is None:
        _notification_manager = NotificationManager()
    return _notification_manager


async def send_notification(message: str) -> bool:
    """
    Send a notification via configured channels (Telegram + Discord).

    Args:
        message: Message text to send.

    Returns:
        True if message sent to at least one channel successfully.
    """
    manager = get_notification_manager()
    results = await asyncio.gather(
        manager.send_telegram(message),
        manager.send_discord(message),
        return_exceptions=True,
    )
    return any(r is True for r in results)


def send_notification_sync(message: str) -> bool:
    """
    Send a notification synchronously.

    Args:
        message: Message text to send.

    Returns:
        True if message sent successfully.
    """
    manager = get_notification_manager()
    return manager.send_telegram_sync(message)


async def notify_signal(signal: dict[str, Any]) -> None:
    """
    Send a notification for a new trading signal.

    Uses high-visibility Discord embeds for 8/10+ conviction signals,
    while still falling back to Telegram/plain text through send_notification.
    """
    message = (
        f"🎯 <b>New Signal</b>\n"
        f"Strategy: {signal.get('strategy', 'Unknown')}\n"
        f"Market: {signal.get('market_question', 'N/A')[:50]}...\n"
        f"Action: {signal.get('signal_type', 'N/A')}\n"
        f"Size: ${float(signal.get('recommended_size', 0) or 0):.2f}\n"
        f"Price: ${float(signal.get('market_price', 0) or 0):.4f}\n"
        f"Edge: {float(signal.get('edge', 0) or 0):.2%}"
    )

    manager = get_notification_manager()
    tasks = [manager.send_telegram(message)]

    if manager.discord_enabled and manager.settings.discord_webhook_url:
        confidence = float(signal.get("confidence", 0) or 0)
        score = max(1.0, min(10.0, round(confidence * 10, 1)))
        tasks.append(
            send_discord_signal(
                webhook_url=manager.settings.discord_webhook_url,
                question=signal.get("market_question", "N/A"),
                platform=signal.get("platform", "polymarket"),
                action=str(signal.get("signal_type", "N/A")),
                price=float(signal.get("market_price", 0) or 0),
                edge=float(signal.get("edge", 0) or 0),
                kelly_size=float(signal.get("recommended_size", 0) or 0),
                score=score,
                strategy=signal.get("strategy", "unknown"),
                analysis=signal.get("reasoning", ""),
                expires=str(signal.get("expires_at")) if signal.get("expires_at") else None,
            )
        )

    await asyncio.gather(*tasks, return_exceptions=True)


async def notify_trade(trade: dict[str, Any]) -> None:
    """
    Send a notification for an executed trade.
    """
    emoji = "🟢" if trade.get("side") == "BUY" else "🔴"

    message = (
        f"{emoji} <b>Trade Executed</b>\n"
        f"Market: {trade.get('market_question', 'N/A')[:50]}...\n"
        f"Side: {trade.get('side', 'N/A')}\n"
        f"Size: {float(trade.get('size', 0) or 0):.4f} @ ${float(trade.get('price', 0) or 0):.4f}\n"
        f"Value: ${float(trade.get('value', 0) or 0):.2f}\n"
        f"EV: ${float(trade.get('edge', 0) or 0):.4f}"
    )

    manager = get_notification_manager()
    tasks = [manager.send_telegram(message)]

    if manager.discord_enabled and manager.settings.discord_webhook_url:
        tasks.append(
            send_trade_executed(
                webhook_url=manager.settings.discord_webhook_url,
                question=trade.get("market_question", "N/A"),
                action=str(trade.get("side", "N/A")),
                price=float(trade.get("price", 0) or 0),
                size=float(trade.get("value", trade.get("size", 0)) or 0),
                dry_run=bool(manager.settings.dry_run),
            )
        )

    await asyncio.gather(*tasks, return_exceptions=True)


async def notify_position_closed(position: dict[str, Any]) -> None:
    """
    Send a notification for a closed position.

    Args:
        position: Position data dictionary.
    """
    pnl = position.get("realized_pnl", 0)
    emoji = "✅" if pnl >= 0 else "❌"

    message = (
        f"{emoji} <b>Position Closed</b>\n"
        f"Market: {position.get('market_question', 'N/A')[:50]}...\n"
        f"P&L: <b>${pnl:+.2f}</b>\n"
        f"Return: {position.get('return_pct', 0):+.2f}%"
    )

    await send_notification(message)


async def notify_risk_limit(limit_type: str, current: float, limit: float) -> None:
    """
    Send a notification for risk limit breach.

    Args:
        limit_type: Type of limit (e.g., "daily_loss").
        current: Current value.
        limit: Limit value.
    """
    message = (
        f"⚠️ <b>Risk Limit Alert</b>\n"
        f"Type: {limit_type}\n"
        f"Current: ${current:.2f}\n"
        f"Limit: ${limit:.2f}\n"
        f"Trading may be halted."
    )

    await send_notification(message)


async def notify_portfolio_summary(metrics: dict[str, Any]) -> None:
    """
    Send a portfolio summary notification.

    Args:
        metrics: Portfolio metrics dictionary.
    """
    emoji = "📈" if metrics.get("total_pnl", 0) >= 0 else "📉"

    message = (
        f"{emoji} <b>Portfolio Summary</b>\n"
        f"Balance: ${metrics.get('balance', 0):.2f}\n"
        f"Total P&L: <b>${metrics.get('total_pnl', 0):+.2f}</b>\n"
        f"Return: {metrics.get('return_pct', 0):+.2f}%\n"
        f"Open Positions: {metrics.get('open_positions', 0)}"
    )

    await send_notification(message)


async def notify_error(error: str, context: str = "") -> None:
    """
    Send an error notification.

    Args:
        error: Error message.
        context: Additional context about the error.
    """
    message = (
        f"🚨 <b>Error</b>\n"
        f"{context}\n\n"
        f"<code>{error[:200]}</code>"
    )

    await send_notification(message)
