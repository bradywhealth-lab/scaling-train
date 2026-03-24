"""
Trade execution with retry logic and slippage protection.

Handles the actual execution of trades with proper error handling,
retry logic, and safety checks.
"""

import asyncio
from decimal import Decimal
from typing import Optional

from config import get_settings
from config.constants import DEFAULT_SLIPPAGE_TOLERANCE, SIDE_BUY, SIDE_SELL
from core.client import PolymarketClient
from core.models import Market, Order, OrderSide, OrderStatus, Signal, Trade, TradeSide
from core.orderbook import OrderBookAnalyzer
from utils.logger import get_logger

logger = get_logger(__name__)


class TradeExecutor:
    """
    Executes trades with safety checks and retry logic.

    Features:
    - Slippage protection
    - Automatic retries on transient failures
    - Order confirmation and status checking
    - Dry run support for testing
    """

    def __init__(self, client: Optional[PolymarketClient] = None) -> None:
        """
        Initialize the trade executor.

        Args:
            client: CLOB client instance. If None, creates default.
        """
        self.settings = get_settings()
        self.client = client or PolymarketClient()
        self.retries = 3
        self.retry_delay = 1.0  # seconds

    async def execute_signal(
        self,
        signal: Signal,
        market: Market,
        max_retries: Optional[int] = None,
    ) -> Optional[Order]:
        """
        Execute a trading signal.

        Args:
            signal: Trading signal to execute.
            market: Target market.
            max_retries: Maximum number of retry attempts.

        Returns:
            Order object if successful, None otherwise.

        Raises:
            ValueError: If signal validation fails.
        """
        # Validate signal
        if not signal.is_valid:
            logger.warning(f"Signal {signal.signal_id} is expired or invalid")
            return None

        if signal.recommended_size is None or signal.recommended_size <= 0:
            logger.warning(f"Signal {signal.signal_id} has invalid size: {signal.recommended_size}")
            return None

        # Check dry run
        if self.settings.dry_run:
            return await self._execute_dry_run(signal, market)

        # Execute real trade
        return await self._execute_trade(signal, market, max_retries)

    async def _execute_dry_run(self, signal: Signal, market: Market) -> Order:
        """Execute a simulated trade in dry run mode."""
        logger.info(f"[DRY RUN] Executing signal: {signal.signal_type.value} {signal.market_question}")

        # Calculate limit price with slippage protection
        limit_price = self._calculate_limit_price(signal)

        order = Order(
            order_id=f"dry_run_{signal.signal_id}",
            market_id=signal.market_id,
            token_id=signal.token_id,
            side=OrderSide.BUY if signal.side == TradeSide.BUY else OrderSide.SELL,
            price=limit_price,
            size=signal.recommended_size,
            status=OrderStatus.FILLED,  # Assume filled in dry run
            filled_size=signal.recommended_size,
            filled_at=signal.generated_at,
            avg_fill_price=signal.market_price,
        )

        logger.info(f"[DRY RUN] Order simulated: {order.side.value} {order.size} @ ${order.price:.4f}")

        return order

    async def _execute_trade(
        self,
        signal: Signal,
        market: Market,
        max_retries: Optional[int],
    ) -> Optional[Order]:
        """Execute a real trade with retry logic."""
        retries = max_retries or self.retries
        last_error = None

        # Calculate limit price with slippage protection
        limit_price = self._calculate_limit_price(signal)

        # Get order book for slippage check
        orderbook = market.get_orderbook(signal.outcome)

        # Verify liquidity
        if orderbook:
            side_str = "buy" if signal.side == TradeSide.BUY else "sell"
            try:
                available_liquidity = OrderBookAnalyzer.get_available_liquidity(
                    orderbook, side_str, limit_price
                )
                if available_liquidity < signal.recommended_size:
                    logger.warning(
                        f"Insufficient liquidity for {signal.signal_id}: "
                        f"need {signal.recommended_size}, available {available_liquidity}"
                    )
                    return None
            except Exception as e:
                logger.warning(f"Could not verify liquidity: {e}")

        for attempt in range(retries):
            try:
                # Ensure sufficient allowance before placing order
                await self.client.ensure_allowance(signal.recommended_size * limit_price)

                # Place the order
                order = await self.client.place_order(
                    token_id=signal.token_id,
                    side=OrderSide.BUY if signal.side == TradeSide.BUY else OrderSide.SELL,
                    price=limit_price,
                    size=signal.recommended_size,
                )

                logger.info(
                    f"Order placed: {order.side.value} {order.size} @ ${order.price:.4f} "
                    f"(ID: {order.order_id})"
                )

                # Wait for confirmation
                confirmed_order = await self._wait_for_confirmation(order)

                if confirmed_order:
                    logger.info(f"Order confirmed: {confirmed_order.order_id}")
                    return confirmed_order

                return order

            except Exception as e:
                last_error = e
                logger.warning(f"Order attempt {attempt + 1}/{retries} failed: {e}")

                if attempt < retries - 1:
                    await asyncio.sleep(self.retry_delay * (2**attempt))  # Exponential backoff

        logger.error(f"Failed to execute order after {retries} attempts: {last_error}")
        return None

    def _calculate_limit_price(self, signal: Signal) -> Decimal:
        """
        Calculate limit price with slippage protection.

        For buys, use a higher limit to ensure execution.
        For sells, use a lower limit to ensure execution.
        """
        slippage = self.settings.dry_run or DEFAULT_SLIPPAGE_TOLERANCE

        if signal.side == TradeSide.BUY:
            # Willing to pay slightly more
            limit_price = signal.market_price * (1 + slippage)
        else:
            # Willing to accept slightly less
            limit_price = signal.market_price * (1 - slippage)

        # Clamp to valid range
        limit_price = max(Decimal("0.01"), min(Decimal("0.99"), limit_price))

        return limit_price

    async def _wait_for_confirmation(
        self,
        order: Order,
        timeout: float = 10.0,
        check_interval: float = 0.5,
    ) -> Optional[Order]:
        """
        Wait for an order to be confirmed and filled.

        Args:
            order: Order to check.
            timeout: Maximum time to wait in seconds.
            check_interval: Time between checks in seconds.

        Returns:
            Confirmed order or None if timeout.
        """
        if not order.order_id:
            return order

        start_time = asyncio.get_event_loop().time()

        while True:
            # Check timeout
            elapsed = asyncio.get_event_loop().time() - start_time
            if elapsed >= timeout:
                logger.warning(f"Order confirmation timeout for {order.order_id}")
                return None

            # Check order status
            try:
                order_data = await self.client.get_order(order.order_id)

                if order_data:
                    status = order_data.get("status", "").lower()

                    if status == "filled":
                        order.status = OrderStatus.FILLED
                        order.filled_size = Decimal(str(order_data.get("filledSize", order.size)))
                        order.avg_fill_price = Decimal(str(order_data.get("averagePrice", order.price)))
                        order.transaction_hash = order_data.get("transactionHash")
                        return order

                    elif status in ("cancelled", "expired"):
                        order.status = OrderStatus.CANCELLED if status == "cancelled" else OrderStatus.EXPIRED
                        return order

            except Exception as e:
                logger.debug(f"Error checking order status: {e}")

            # Wait before next check
            await asyncio.sleep(check_interval)

    async def cancel_order(self, order_id: str) -> bool:
        """
        Cancel an open order.

        Args:
            order_id: Order ID to cancel.

        Returns:
            True if cancellation successful.
        """
        if self.settings.dry_run:
            logger.info(f"[DRY RUN] Cancelling order: {order_id}")
            return True

        try:
            result = await self.client.cancel_order(order_id)
            logger.info(f"Order cancelled: {order_id}")
            return result
        except Exception as e:
            logger.error(f"Failed to cancel order {order_id}: {e}")
            return False

    async def cancel_all_orders(self, token_id: Optional[str] = None) -> int:
        """
        Cancel all open orders, optionally filtered by token.

        Args:
            token_id: Optional token ID to filter orders.

        Returns:
            Number of orders cancelled.
        """
        if self.settings.dry_run:
            logger.info(f"[DRY RUN] Cancelling all orders" + (f" for {token_id}" if token_id else ""))
            return 0

        try:
            count = await self.client.cancel_all_orders(token_id)
            logger.info(f"Cancelled {count} orders")
            return count
        except Exception as e:
            logger.error(f"Failed to cancel orders: {e}")
            return 0

    async def place_limit_order(
        self,
        token_id: str,
        side: OrderSide,
        price: Decimal,
        size: Decimal,
    ) -> Optional[Order]:
        """
        Place a limit order directly.

        Args:
            token_id: Token ID to trade.
            side: Order side.
            price: Limit price.
            size: Order size.

        Returns:
            Order object if successful.
        """
        if self.settings.dry_run:
            logger.info(f"[DRY RUN] Limit order: {side.value} {size} @ ${price:.4f}")
            return Order(
                order_id=f"dry_run_{token_id}",
                token_id=token_id,
                side=side,
                price=price,
                size=size,
                status=OrderStatus.OPEN,
            )

        try:
            return await self.client.place_order(token_id, side, price, size)
        except Exception as e:
            logger.error(f"Failed to place limit order: {e}")
            return None

    async def place_market_order(
        self,
        token_id: str,
        side: OrderSide,
        size: Decimal,
        max_slippage: Decimal = DEFAULT_SLIPPAGE_TOLERANCE,
    ) -> Optional[Order]:
        """
        Place a market order (executes immediately).

        Uses current market price with slippage tolerance.

        Args:
            token_id: Token ID to trade.
            side: Order side.
            size: Order size.
            max_slippage: Maximum slippage tolerance.

        Returns:
            Order object if successful.
        """
        # Get current market price
        try:
            price_data = await self.client.get_market_prices(token_id)
            if side == OrderSide.BUY:
                current_price = Decimal(str(price_data.get("ask", 0.5)))
            else:
                current_price = Decimal(str(price_data.get("bid", 0.5)))

            if current_price == 0:
                logger.warning(f"No current price for {token_id}")
                return None

            # Calculate limit price with slippage
            if side == OrderSide.BUY:
                limit_price = current_price * (1 + max_slippage)
            else:
                limit_price = current_price * (1 - max_slippage)

            return await self.place_limit_order(token_id, side, limit_price, size)

        except Exception as e:
            logger.error(f"Failed to place market order: {e}")
            return None

    async def get_open_orders(self, token_id: Optional[str] = None) -> list[dict]:
        """
        Get all open orders.

        Args:
            token_id: Optional token ID filter.

        Returns:
            List of open orders.
        """
        try:
            return await self.client.get_open_orders(token_id)
        except Exception as e:
            logger.error(f"Failed to get open orders: {e}")
            return []

    def create_trade_record(
        self,
        signal: Signal,
        order: Order,
        market: Market,
    ) -> Trade:
        """
        Create a trade record from a signal and order.

        Args:
            signal: Original signal.
            order: Executed order.
            market: Market data.

        Returns:
            Trade object.
        """
        return Trade(
            trade_id=f"{signal.signal_id}_{order.order_id}",
            market_id=signal.market_id,
            market_question=signal.market_question,
            token_id=signal.token_id,
            side=signal.side,
            price=order.avg_fill_price or order.price,
            size=order.filled_size or order.size,
            value=(order.avg_fill_price or order.price) * (order.filled_size or order.size),
            strategy=signal.strategy,
            signal=signal.signal_type,
            market_price=signal.market_price,
            our_probability=signal.our_probability,
            edge=signal.edge,
            executed_at=order.filled_at or order.created_at,
            transaction_hash=order.transaction_hash,
        )
