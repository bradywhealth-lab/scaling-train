"""
Crypto listings signal source.

Looks for exchange listing announcements and compares them against related
Polymarket listing markets.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

import httpx

from core.models import Market
from utils.logger import get_logger

logger = get_logger(__name__)

COINGECKO_COINS_URL = "https://api.coingecko.com/api/v3/coins/list"
EXCHANGE_FEEDS = {
    "coinbase": "https://www.coinbase.com/blog.rss",
    "kraken": "https://blog.kraken.com/feed",
    "binance": "https://www.binance.com/en/support/announcement/rss",
}


class CryptoListingsClient:
    """Monitor listing announcements for listing-related Polymarket edges."""

    def __init__(self) -> None:
        self._client: httpx.AsyncClient | None = None

    @property
    def client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(
                timeout=30.0,
                headers={"User-Agent": "KingMoneyMaker/2.0"},
            )
        return self._client

    async def close(self) -> None:
        if self._client:
            await self._client.aclose()
            self._client = None

    async def get_coin_catalog(self) -> list[dict[str, Any]]:
        """Fetch the CoinGecko coin list."""
        try:
            response = await self.client.get(COINGECKO_COINS_URL)
            response.raise_for_status()
            return response.json()
        except Exception as exc:
            logger.warning(f"CoinGecko coin list fetch failed: {exc}")
            return []

    async def get_exchange_announcements(self) -> list[dict[str, str]]:
        """Fetch recent exchange announcement headlines from RSS feeds."""
        announcements: list[dict[str, str]] = []
        for exchange, feed_url in EXCHANGE_FEEDS.items():
            try:
                response = await self.client.get(feed_url)
                response.raise_for_status()
                root = ET.fromstring(response.text)
                for item in root.findall(".//item")[:15]:
                    title = item.findtext("title", default="")
                    link = item.findtext("link", default="")
                    pub_date = item.findtext("pubDate", default="")
                    if "list" not in title.lower() and "roadmap" not in title.lower() and "support" not in title.lower():
                        continue
                    announcements.append({
                        "exchange": exchange,
                        "title": title,
                        "link": link,
                        "published_at": pub_date,
                    })
            except Exception as exc:
                logger.warning(f"Failed to parse {exchange} announcements: {exc}")
        return announcements

    async def find_opportunities(self, markets: list[Market]) -> list[dict[str, Any]]:
        """Find listing markets trading below the estimated true probability."""
        announcements = await self.get_exchange_announcements()
        if not announcements:
            return []

        opportunities: list[dict[str, Any]] = []
        for announcement in announcements:
            exchange = announcement["exchange"]
            title = announcement["title"]
            inferred_coin = self._extract_coin_symbol(title)
            if not inferred_coin:
                continue

            for market in markets:
                if not market.is_open:
                    continue
                question = market.question.lower()
                if exchange not in question:
                    continue
                if inferred_coin.lower() not in question and inferred_coin.upper() not in market.question:
                    continue

                market_price = market.best_yes_price or Decimal("0.5")
                estimated_probability = Decimal("0.90") if "will list" in question or "listed" in title.lower() else Decimal("0.85")
                edge = estimated_probability - market_price
                if edge <= Decimal("0.10"):
                    continue

                opportunities.append({
                    "market_id": market.market_id,
                    "question": market.question,
                    "exchange": exchange,
                    "coin": inferred_coin.upper(),
                    "market_price": market_price,
                    "estimated_probability": estimated_probability,
                    "edge": edge,
                    "confidence": Decimal("0.80"),
                    "announcement_title": title,
                    "announcement_link": announcement["link"],
                    "detected_at": datetime.now(timezone.utc).isoformat(),
                })

        return opportunities

    def _extract_coin_symbol(self, title: str) -> str | None:
        """Extract a likely coin symbol or ticker from an announcement headline."""
        paren_match = re.search(r"\(([A-Z0-9]{2,10})\)", title)
        if paren_match:
            return paren_match.group(1)

        uppercase_match = re.findall(r"\b[A-Z0-9]{2,10}\b", title)
        for candidate in uppercase_match:
            if candidate not in {"USD", "USDC", "BTC", "ETH"}:
                return candidate
        return None
