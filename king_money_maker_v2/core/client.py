"""
Polymarket CLOB client wrapper.

Provides a clean interface to the Polymarket CLOB API using py-clob-client.
Handles authentication, connection management, and common operations.
"""

import asyncio
from decimal import Decimal
from typing import Any

from py_clob_client.client import ClobClient
from py_clob_client.constants import POLYGON
from py_clob_client.exceptions import PolyApiException, PolyException
from py_clob_client.clob_types import OrderArgs

from config import get_settings
from config.constants import CLOB_API_URL, POLYGON_CHAIN_ID
from core.models import Order, OrderSide, OrderStatus


class PolymarketClient:
    """
    Wrapper around Polymarket CLOB client.

    Provides methods for placing orders, checking balances,
    and managing trades with proper error handling.
    """

    def __init__(self) -> None:
        """Initialize the CLOB client with credentials from settings."""
        self.settings = get_settings()
        self._client: ClobClient | None = None
        self._address: str | None = None

    @property
    def client(self) -> ClobClient:
        """Get or create the CLOB client."""
        if self._client is None:
            self._client = self._create_client()
        return self._client

    def _create_client(self) -> ClobClient:
        """Create a new CLOB client instance."""
        # Use provided API credentials or derive from private key
        if self.settings.polymarket_api_key and self.settings.polymarket_secret:
            client = ClobClient(
                CLOB_API_URL,
                key=self.settings.polymarket_api_key,
                secret=self.settings.polymarket_secret,
                signature_type="POLYMARTIAN",
                funder=self.settings.polymarket_passphrase,
            )
        else:
            # Derive credentials from private key
            client = ClobClient(
                CLOB_API_URL,
                chain_id=POLYGON_CHAIN_ID,
                signature_type="ethereum",
                key=self.settings.polymarket_private_key,
            )

        # Store the wallet address
        self._address = self._derive_address()

        return client

    def _derive_address(self) -> str:
        """Derive wallet address from private key."""
        from eth_account import Account

        # Add 0x prefix if not present
        key = self.settings.polymarket_private_key
        if not key.startswith("0x"):
            key = "0x" + key

        account = Account.from_key(key)
        return account.address

    @property
    def address(self) -> str:
        """Get the wallet address."""
        if self._address is None:
            self._address = self._derive_address()
        return self._address

    async def get_balance(self) -> Decimal:
        """
        Get the USDC balance of the wallet.

        Returns:
            Balance in USDC as a Decimal.
        """
        try:
            balance_response = await asyncio.to_thread(self.client.get_balance)
            return Decimal(str(balance_response))
        except PolyApiException as e:
            raise RuntimeError(f"Failed to get balance: {e}") from e

    async def get_allowance(self) -> Decimal:
        """
        Get the USDC allowance for the CLOB contract.

        Returns:
            Allowance in USDC as a Decimal.
        """
        try:
            allowance_response = await asyncio.to_thread(self.client.get_allowance)
            return Decimal(str(allowance_response))
        except PolyApiException as e:
            raise RuntimeError(f"Failed to get allowance: {e}") from e

    async def approve_allowance(self, amount: Decimal | None = None) -> str:
        """
        Approve USDC spending for the CLOB contract.

        Args:
            amount: Amount to approve. If None, approves max uint256.

        Returns:
            Transaction hash.
        """
        try:
            if amount is not None:
                # Convert to integer (USDC has 6 decimals)
                amount_int = int(amount * 10**6)
            else:
                amount_int = 2**256 - 1  # Max uint256

            response = await asyncio.to_thread(
                self.client.create_approval, amount_int
            )
            return response
        except PolyApiException as e:
            raise RuntimeError(f"Failed to approve allowance: {e}") from e

    async def place_order(
        self,
        token_id: str,
        side: OrderSide,
        price: Decimal,
        size: Decimal,
    ) -> Order:
        """
        Place a limit order on the CLOB.

        Args:
            token_id: Token ID to trade.
            side: Order side (BUY or SELL).
            price: Limit price (0-1).
            size: Order size in tokens.

        Returns:
            Order object with order ID if successful.

        Raises:
            RuntimeError: If order placement fails.
        """
        try:
            # Convert price and size to integers
            # Price is in cents (0-100), size is in tokens scaled by 10^18
            price_int = int(price * 100)
            size_int = int(size * 10**18)

            order_args = OrderArgs(
                token_id=token_id,
                side=side.value,
                price=price_int,
                size=size_int,
            )

            response = await asyncio.to_thread(self.client.post_order, order_args)

            return Order(
                order_id=response.get("orderId"),
                token_id=token_id,
                side=side,
                price=price,
                size=size,
                status=OrderStatus.OPEN,
            )

        except PolyApiException as e:
            raise RuntimeError(f"Failed to place order: {e}") from e

    async def cancel_order(self, order_id: str) -> bool:
        """
        Cancel an order.

        Args:
            order_id: Order ID to cancel.

        Returns:
            True if cancellation was successful.
        """
        try:
            await asyncio.to_thread(self.client.cancel_order, order_id)
            return True
        except PolyApiException as e:
            raise RuntimeError(f"Failed to cancel order: {e}") from e

    async def cancel_all_orders(self, token_id: str | None = None) -> int:
        """
        Cancel all orders, optionally filtered by token.

        Args:
            token_id: Optional token ID to filter orders.

        Returns:
            Number of orders cancelled.
        """
        try:
            response = await asyncio.to_thread(
                self.client.cancel_orders,
                token_id=token_id,
            )
            return len(response) if isinstance(response, list) else 1
        except PolyApiException as e:
            raise RuntimeError(f"Failed to cancel orders: {e}") from e

    async def get_open_orders(self, token_id: str | None = None) -> list[dict[str, Any]]:
        """
        Get all open orders.

        Args:
            token_id: Optional token ID to filter orders.

        Returns:
            List of open orders as dictionaries.
        """
        try:
            response = await asyncio.to_thread(self.client.get_orders)
            orders = response if isinstance(response, list) else response.get("data", [])
            if token_id:
                orders = [o for o in orders if o.get("token_id") == token_id]
            return orders
        except PolyApiException as e:
            raise RuntimeError(f"Failed to get open orders: {e}") from e

    async def get_order(self, order_id: str) -> dict[str, Any] | None:
        """
        Get a specific order by ID.

        Args:
            order_id: Order ID to fetch.

        Returns:
            Order data or None if not found.
        """
        try:
            response = await asyncio.to_thread(self.client.get_order, order_id)
            return response
        except PolyApiException as e:
            # Order might not exist
            return None

    async def get_order_book(self, token_id: str) -> dict[str, Any]:
        """
        Get the order book for a token.

        Args:
            token_id: Token ID to fetch order book for.

        Returns:
            Order book data with bids and asks.
        """
        try:
            response = await asyncio.to_thread(self.client.get_order_book, token_id)
            return response
        except PolyApiException as e:
            raise RuntimeError(f"Failed to get order book: {e}") from e

    async def get_market_prices(self, token_id: str) -> dict[str, Any]:
        """
        Get current market prices for a token.

        Args:
            token_id: Token ID to fetch prices for.

        Returns:
            Dictionary with price data.
        """
        try:
            response = await asyncio.to_thread(self.client.get_price, token_id)
            return response
        except PolyApiException as e:
            raise RuntimeError(f"Failed to get prices: {e}") from e

    async def get_positions(self) -> list[dict[str, Any]]:
        """
        Get current open positions.

        Returns:
            List of position data.
        """
        try:
            # This is a placeholder - actual implementation depends on CLOB API
            # In practice, you'd track positions locally or query via portfolio API
            return []
        except PolyApiException as e:
            raise RuntimeError(f"Failed to get positions: {e}") from e

    def is_dry_run(self) -> bool:
        """Check if running in dry run mode."""
        return self.settings.dry_run

    async def ensure_allowance(self, amount: Decimal) -> None:
        """
        Ensure sufficient allowance for trading.

        Args:
            amount: Amount of USDC to ensure allowance for.

        Raises:
            RuntimeError: If allowance approval fails.
        """
        if self.is_dry_run():
            return

        current_allowance = await self.get_allowance()
        if current_allowance < amount:
            await self.approve_allowance(amount)


# Global client instance
_client: PolymarketClient | None = None


def get_client() -> PolymarketClient:
    """Get the global CLOB client instance."""
    global _client
    if _client is None:
        _client = PolymarketClient()
    return _client
