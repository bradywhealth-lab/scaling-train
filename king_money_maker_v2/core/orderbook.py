"""
Order book analysis utilities.

Provides functions for analyzing order books, calculating spreads,
and determining optimal trade execution.
"""

from decimal import Decimal
from typing import Optional

from core.models import OrderBook, OrderBookLevel
from utils.math_helpers import calculate_implied_probability


class OrderBookAnalyzer:
    """
    Analyzes order books to extract trading insights.

    Provides methods for:
    - Finding best bid/ask prices
    - Calculating spreads and liquidity
    - Determining optimal entry prices
    - Estimating slippage for trades
    """

    @staticmethod
    def get_best_bid(book: OrderBook) -> Optional[OrderBookLevel]:
        """Get the highest bid (buy order) from the order book."""
        return book.best_bid

    @staticmethod
    def get_best_ask(book: OrderBook) -> Optional[OrderBookLevel]:
        """Get the lowest ask (sell order) from the order book."""
        return book.best_ask

    @staticmethod
    def get_mid_price(book: OrderBook) -> Optional[Decimal]:
        """Calculate the mid price from best bid and ask."""
        return book.mid_price

    @staticmethod
    def get_spread(book: OrderBook, price: bool = True) -> Optional[Decimal]:
        """
        Get the bid-ask spread.

        Args:
            price: If True, return price spread. If False, return percentage spread.

        Returns:
            Spread as Decimal or None if no bid/ask available.
        """
        spread = book.spread
        if spread is None:
            return None

        if not price:
            # Return as percentage of mid price
            mid = book.mid_price
            if mid and mid > 0:
                return (spread / mid) * 100

        return spread

    @staticmethod
    def get_available_liquidity(book: OrderBook, side: str, max_price: Optional[Decimal] = None) -> Decimal:
        """
        Calculate total available liquidity at or better than a price.

        Args:
            book: Order book to analyze.
            side: "buy" for ask side (selling to us), "sell" for bid side (buying from us).
            max_price: Maximum price to include in liquidity calculation.

        Returns:
            Total liquidity as Decimal.
        """
        if side.lower() in ("buy", "bid"):
            # We're buying, so look at asks
            levels = book.asks
            if max_price is None:
                max_price = Decimal("1.0")
        else:
            # We're selling, so look at bids
            levels = book.bids
            if max_price is None:
                max_price = Decimal("0.0")
                # For sell side, include all bids
                max_price = Decimal("1.0")

        total_liquidity = Decimal("0")

        for level in levels:
            if side.lower() in ("buy", "bid"):
                # Buying: include asks at or below max_price
                if level.price <= max_price:
                    total_liquidity += level.size
                else:
                    break  # Asks are sorted ascending
            else:
                # Selling: include bids at or above min_price
                if level.price >= max_price:
                    total_liquidity += level.size
                else:
                    break  # Bids are sorted descending

        return total_liquidity

    @staticmethod
    def estimate_slippage(
        book: OrderBook,
        side: str,
        size: Decimal,
        limit_price: Optional[Decimal] = None,
    ) -> tuple[Decimal, Decimal]:
        """
        Estimate the slippage and average fill price for an order.

        Args:
            book: Order book to analyze.
            side: "buy" or "sell".
            size: Order size in tokens.
            limit_price: Optional limit price constraint.

        Returns:
            Tuple of (average_fill_price, total_cost) including estimated slippage.

        Raises:
            ValueError: If insufficient liquidity.
        """
        is_buy = side.lower() in ("buy", "bid")

        # Select appropriate order book side
        levels = book.asks if is_buy else book.bids

        if not levels:
            raise ValueError(f"No {'asks' if is_buy else 'bids'} available")

        remaining_size = size
        total_cost = Decimal("0")
        weighted_price = Decimal("0")

        for level in levels:
            if remaining_size <= 0:
                break

            # Check limit price constraint
            if limit_price is not None:
                if is_buy and level.price > limit_price:
                    break
                if not is_buy and level.price < limit_price:
                    break

            # Fill from this level
            fill_size = min(remaining_size, level.size)
            level_cost = fill_size * level.price
            total_cost += level_cost
            weighted_price += level.price * fill_size
            remaining_size -= fill_size

        if remaining_size > 0:
            raise ValueError(
                f"Insufficient liquidity. Cannot fill {size} tokens. "
                f"Only {size - remaining_size} available."
            )

        avg_fill_price = weighted_price / size

        return avg_fill_price, total_cost

    @staticmethod
    def find_optimal_order_size(
        book: OrderBook,
        side: str,
        max_cost: Decimal,
        max_slippage_pct: Decimal = Decimal("2"),
    ) -> Decimal:
        """
        Find the optimal order size given cost and slippage constraints.

        Args:
            book: Order book to analyze.
            side: "buy" or "sell".
            max_cost: Maximum cost in USDC.
            max_slippage_pct: Maximum acceptable slippage percentage.

        Returns:
            Optimal order size in tokens.
        """
        is_buy = side.lower() in ("buy", "bid")
        levels = book.asks if is_buy else book.bids

        if not levels:
            return Decimal("0")

        # Start with best price
        best_price = levels[0].price

        # Calculate max acceptable price with slippage
        if is_buy:
            max_acceptable_price = best_price * (1 + max_slippage_pct / 100)
        else:
            max_acceptable_price = best_price * (1 - max_slippage_pct / 100)

        # Find optimal size using binary search
        min_size = Decimal("0.01")
        max_size = Decimal("1000")  # Arbitrary large number

        optimal_size = Decimal("0")

        for _ in range(20):  # 20 iterations is plenty for precision
            mid_size = (min_size + max_size) / 2

            try:
                avg_price, total_cost = OrderBookAnalyzer.estimate_slippage(
                    book, side, mid_size
                )

                # Check constraints
                slippage_ok = (
                    (avg_price <= max_acceptable_price) if is_buy
                    else (avg_price >= max_acceptable_price)
                )
                cost_ok = total_cost <= max_cost

                if slippage_ok and cost_ok:
                    optimal_size = mid_size
                    min_size = mid_size
                else:
                    max_size = mid_size

            except ValueError:
                # Insufficient liquidity, reduce max size
                max_size = mid_size

        return optimal_size

    @staticmethod
    def analyze_depth(book: OrderBook, depth_levels: int = 5) -> dict[str, Decimal]:
        """
        Analyze order book depth at various levels.

        Args:
            book: Order book to analyze.
            depth_levels: Number of levels to analyze.

        Returns:
            Dictionary with depth statistics.
        """
        # Bid side depth
        bid_depth = Decimal("0")
        bid_value = Decimal("0")
        for i, level in enumerate(book.bids[:depth_levels]):
            bid_depth += level.size
            bid_value += level.size * level.price

        # Ask side depth
        ask_depth = Decimal("0")
        ask_value = Decimal("0")
        for i, level in enumerate(book.asks[:depth_levels]):
            ask_depth += level.size
            ask_value += level.size * level.price

        # Imbalance
        total_depth = bid_depth + ask_depth
        if total_depth > 0:
            imbalance = ((bid_depth - ask_depth) / total_depth) * 100
        else:
            imbalance = Decimal("0")

        return {
            "bid_depth": bid_depth,
            "ask_depth": ask_depth,
            "bid_value": bid_value,
            "ask_value": ask_value,
            "total_depth": total_depth,
            "imbalance_pct": imbalance,
            "spread": book.spread or Decimal("0"),
        }

    @staticmethod
    def is_liquidity_sufficient(
        book: OrderBook,
        side: str,
        size: Decimal,
        min_liquidity: Decimal = Decimal("10"),
    ) -> bool:
        """
        Check if there's sufficient liquidity for a trade.

        Args:
            book: Order book to check.
            side: "buy" or "sell".
            size: Trade size in tokens.
            min_liquidity: Minimum required liquidity multiplier.

        Returns:
            True if liquidity is sufficient.
        """
        try:
            available = OrderBookAnalyzer.get_available_liquidity(book, side)
            return available >= size * min_liquidity
        except Exception:
            return False


def calculate_market_implied_probability(market: "Market") -> Optional[Decimal]:
    """
    Calculate the market-implied probability from order books.

    For binary markets, this is simply the YES price.
    For multi-outcome markets, uses LMSR normalization.

    Args:
        market: Market to analyze.

    Returns:
        Implied probability as Decimal or None if not available.
    """
    if market.best_yes_price is not None:
        return market.best_yes_price

    if market.yes_orderbook and market.yes_orderbook.mid_price:
        return market.yes_orderbook.mid_price

    return None
