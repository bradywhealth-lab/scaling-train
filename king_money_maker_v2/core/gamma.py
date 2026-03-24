"""
Gamma API client for Polymarket public market data.

The Gamma API provides free, public access to market data without authentication.
Use this for fetching markets, prices, and order books.
"""

import asyncio
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

import httpx

from config import get_settings
from config.constants import GAMMA_API_URL, MARKET_STATUS_OPEN, MARKET_STATUS_CLOSED
from core.models import Market, MarketType, OrderBook, OrderBookLevel


class GammaClient:
    """
    Client for the Polymarket Gamma API.

    Provides access to public market data including:
    - Market list and details
    - Order books
    - Price feeds
    - Market events
    """

    def __init__(self) -> None:
        """Initialize the Gamma API client."""
        self.settings = get_settings()
        self._client: httpx.AsyncClient | None = None
        self.base_url = GAMMA_API_URL

    @property
    def client(self) -> httpx.AsyncClient:
        """Get or create the HTTP client."""
        if self._client is None:
            timeout = httpx.Timeout(30.0)
            self._client = httpx.AsyncClient(
                base_url=self.base_url,
                timeout=timeout,
                headers={
                    "User-Agent": "KingMoneyMaker/2.0",
                    "Accept": "application/json",
                },
            )
        return self._client

    async def close(self) -> None:
        """Close the HTTP client."""
        if self._client:
            await self._client.aclose()
            self._client = None

    async def _request(
        self,
        method: str,
        endpoint: str,
        params: dict[str, Any] | None = None,
        json: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """
        Make an HTTP request to the Gamma API.

        Args:
            method: HTTP method (GET, POST, etc.)
            endpoint: API endpoint path
            params: Query parameters
            json: JSON body for POST requests

        Returns:
            Response data as a dictionary.

        Raises:
            RuntimeError: If the request fails.
        """
        url = f"{endpoint}"
        try:
            response = await self.client.request(method, url, params=params, json=json)
            response.raise_for_status()
            return response.json()
        except httpx.HTTPError as e:
            raise RuntimeError(f"Gamma API request failed: {e}") from e

    async def get_markets(
        self,
        limit: int = 100,
        offset: int = 0,
        active: bool = True,
        order: str | None = None,
    ) -> list[Market]:
        """
        Fetch a list of markets from Polymarket.

        Args:
            limit: Maximum number of markets to return (max 100).
            offset: Pagination offset.
            active: Filter for active/open markets only.
            order: Sort order for results (optional).

        Returns:
            List of Market objects.
        """
        params = {
            "limit": min(limit, 100),
            "offset": offset,
            "active": str(active).lower(),
        }
        if order:
            params["order"] = order

        data = await self._request("GET", "/markets", params=params)
        markets = []

        # API returns a plain array, not wrapped in {"data": ...}
        market_list = data if isinstance(data, list) else data.get("data", [])

        for market_data in market_list:
            try:
                market = self._parse_market(market_data)
                markets.append(market)
            except (KeyError, ValueError) as e:
                # Skip invalid markets but continue processing
                continue

        return markets

    async def get_market(self, market_id: str) -> Market | None:
        """
        Fetch a specific market by ID.

        Args:
            market_id: The market ID to fetch.

        Returns:
            Market object or None if not found.
        """
        try:
            data = await self._request("GET", f"/markets/{market_id}")
            return self._parse_market(data)
        except RuntimeError:
            return None

    async def get_markets_by_tag(
        self,
        tag: str,
        limit: int = 100,
    ) -> list[Market]:
        """
        Fetch markets by tag/category.

        Args:
            tag: Tag to filter by (e.g., "weather", "crypto").
            limit: Maximum number of markets to return.

        Returns:
            List of Market objects matching the tag.
        """
        params = {"tag": tag, "limit": min(limit, 100)}
        data = await self._request("GET", "/markets", params=params)

        markets = []
        # API returns a plain array, not wrapped in {"data": ...}
        market_list = data if isinstance(data, list) else data.get("data", [])

        for market_data in market_list:
            try:
                market = self._parse_market(market_data)
                markets.append(market)
            except (KeyError, ValueError):
                continue

        return markets

    async def get_order_book(self, token_id: str) -> OrderBook | None:
        """
        Fetch the order book for a specific token.

        Args:
            token_id: Token ID to fetch order book for.

        Returns:
            OrderBook object or None if not found.
        """
        try:
            data = await self._request("GET", "/markets/orderbook", params={"token_id": token_id})
            return self._parse_order_book(data, token_id)
        except RuntimeError:
            return None

    async def get_price_history(
        self,
        token_id: str,
        period: str = "1d",
    ) -> list[dict[str, Any]]:
        """
        Fetch price history for a token.

        Args:
            token_id: Token ID to fetch history for.
            period: Time period (e.g., "1h", "1d", "1w").

        Returns:
            List of price data points.
        """
        params = {"token_id": token_id, "period": period}
        data = await self._request("GET", "/prices/history", params=params)
        # Handle both array and dict responses
        return data if isinstance(data, list) else data.get("data", [])

    async def get_wallet_activity(
        self,
        wallet_address: str,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        """
        Fetch recent trading activity for a wallet.

        Args:
            wallet_address: Ethereum wallet address.
            limit: Maximum number of events to return.

        Returns:
            List of trading events.
        """
        params = {"wallet": wallet_address, "limit": min(limit, 100)}
        data = await self._request("GET", "/activity/wallet", params=params)
        # Handle both array and dict responses
        return data if isinstance(data, list) else data.get("data", [])

    def _parse_market(self, data: dict[str, Any]) -> Market:
        """Parse raw market data into a Market object."""
        import json

        # Extract basic market info - Gamma API uses camelCase
        condition_id = data.get("conditionId", data.get("condition_id", ""))
        market_id = data.get("id", data.get("market_id", ""))
        question = data.get("question", "")

        # Parse outcomes - Gamma API returns stringified JSON
        outcomes_str = data.get("outcomes", "")
        if outcomes_str:
            try:
                outcomes = json.loads(outcomes_str)
            except (json.JSONDecodeError, TypeError):
                outcomes = ["Yes", "No"]
        else:
            outcomes = ["Yes", "No"]

        # Parse outcome tokens from clobTokenIds
        outcome_tokens = {}
        clob_tokens_str = data.get("clobTokenIds", "")
        if clob_tokens_str:
            try:
                token_ids = json.loads(clob_tokens_str)
                for i, outcome in enumerate(outcomes):
                    if i < len(token_ids):
                        outcome_tokens[outcome] = token_ids[i]
            except (json.JSONDecodeError, TypeError):
                pass

        # Parse prices from outcomePrices
        best_yes_price = None
        best_no_price = None
        outcome_prices_str = data.get("outcomePrices", "")
        if outcome_prices_str:
            try:
                prices = json.loads(outcome_prices_str)
                if len(prices) >= 2:
                    yes_price = Decimal(str(prices[0])) if prices[0] not in (None, "0", "") else None
                    no_price = Decimal(str(prices[1])) if prices[1] not in (None, "0", "") else None
                    if yes_price and yes_price > 0:
                        best_yes_price = yes_price
                    if no_price and no_price > 0:
                        best_no_price = no_price
            except (json.JSONDecodeError, TypeError, ValueError):
                pass

        # Parse end time - Gamma API uses endDate
        end_time = None
        end_date = data.get("endDate", data.get("end_date", ""))
        if end_date:
            try:
                end_time = datetime.fromisoformat(end_date.replace("Z", "+00:00"))
            except (ValueError, AttributeError):
                pass

        # Determine market type
        market_type_str = data.get("marketType", data.get("market_type", "binary"))
        if market_type_str == "categorical":
            market_type = MarketType.CATEGORICAL
        elif market_type_str == "scalar":
            market_type = MarketType.SCALAR
        else:
            market_type = MarketType.BINARY

        # Parse volume - use volumeNum if available
        volume_24h = Decimal(str(data.get("volume24hr", data.get("volume_24h", 0))))
        volume_total = Decimal(str(data.get("volumeNum", data.get("volume", data.get("volume_total", 0)))))

        # Parse liquidity - use liquidityNum if available
        liquidity = Decimal(str(data.get("liquidityNum", data.get("liquidity", 0))))

        # Parse timestamps
        created_at = None
        created_at_str = data.get("createdAt", data.get("created_at", ""))
        if created_at_str:
            try:
                created_at = datetime.fromisoformat(created_at_str.replace("Z", "+00:00"))
            except (ValueError, AttributeError):
                pass

        # Determine status from closed flag
        is_closed = data.get("closed", False)
        status = MARKET_STATUS_CLOSED if is_closed else MARKET_STATUS_OPEN

        return Market(
            condition_id=condition_id,
            market_id=market_id,
            question=question,
            description=data.get("description"),
            outcomes=outcomes,
            outcome_tokens=outcome_tokens,
            market_type=market_type,
            status=status,
            end_time=end_time,
            best_yes_price=best_yes_price,
            best_no_price=best_no_price,
            volume_24h=volume_24h,
            volume_total=volume_total,
            liquidity=liquidity,
            slug=data.get("slug"),
            icon=data.get("icon"),
            tags=data.get("tags", []),
            created_at=created_at,
        )

    def _parse_order_book(self, data: dict[str, Any], token_id: str) -> OrderBook:
        """Parse raw order book data into an OrderBook object."""
        outcome = data.get("outcome", "Unknown")

        # Parse bids
        bids_data = data.get("bids", [])
        bids = []
        for bid in bids_data:
            price = Decimal(str(bid.get("price", 0)))
            size = Decimal(str(bid.get("size", 0)))
            if price > 0 and size > 0:
                bids.append(OrderBookLevel(price=price, size=size))

        # Sort bids descending
        bids.sort(key=lambda x: x.price, reverse=True)

        # Parse asks
        asks_data = data.get("asks", [])
        asks = []
        for ask in asks_data:
            price = Decimal(str(ask.get("price", 0)))
            size = Decimal(str(ask.get("size", 0)))
            if price > 0 and size > 0:
                asks.append(OrderBookLevel(price=price, size=size))

        # Sort asks ascending
        asks.sort(key=lambda x: x.price)

        return OrderBook(
            token_id=token_id,
            outcome=outcome,
            bids=bids,
            asks=asks,
            last_updated=datetime.now(timezone.utc),
        )


# Global client instance
_gamma_client: GammaClient | None = None


def get_gamma_client() -> GammaClient:
    """Get the global Gamma API client instance."""
    global _gamma_client
    if _gamma_client is None:
        _gamma_client = GammaClient()
    return _gamma_client


async def close_gamma_client() -> None:
    """Close the global Gamma API client."""
    global _gamma_client
    if _gamma_client:
        await _gamma_client.close()
        _gamma_client = None
