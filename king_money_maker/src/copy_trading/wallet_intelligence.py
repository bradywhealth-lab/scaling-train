"""
wallet_intelligence.py

Wallet-level performance math for copy trading.
This module is intentionally provider-agnostic: you feed it trade history rows and
it returns ranked wallets based on configurable risk/edge rules.
"""
from __future__ import annotations

from dataclasses import dataclass
from statistics import mean, pstdev
from typing import Iterable, List


@dataclass
class ClosedTrade:
    wallet: str
    market_id: str
    category: str
    side: str
    entry_notional_usd: float
    pnl_usd: float
    won: bool
    opened_at_ts: int
    closed_at_ts: int


@dataclass
class WalletMetrics:
    wallet: str
    trades: int
    win_rate: float
    avg_notional_usd: float
    median_notional_usd: float
    roi: float
    weather_win_rate: float
    weather_trades: int
    sharpe_like: float
    max_drawdown_usd: float
    expectancy_usd: float
    confidence_score: float
    final_score: float


def _median(values: List[float]) -> float:
    if not values:
        return 0.0
    sorted_vals = sorted(values)
    n = len(sorted_vals)
    mid = n // 2
    if n % 2 == 1:
        return sorted_vals[mid]
    return (sorted_vals[mid - 1] + sorted_vals[mid]) / 2.0


def _max_drawdown_from_pnl(pnl_series: List[float]) -> float:
    """
    Computes max drawdown from cumulative realized PnL.
    """
    if not pnl_series:
        return 0.0
    equity = 0.0
    peak = 0.0
    max_dd = 0.0
    for pnl in pnl_series:
        equity += pnl
        if equity > peak:
            peak = equity
        drawdown = peak - equity
        if drawdown > max_dd:
            max_dd = drawdown
    return max_dd


def _confidence_weight(trades: int, min_trade_count: int) -> float:
    """
    Sample-size penalty so tiny sample wallets do not top the leaderboard.
    """
    if trades <= 0:
        return 0.0
    if trades >= min_trade_count:
        return 1.0
    return trades / float(min_trade_count)


def compute_wallet_metrics(
    trades: Iterable[ClosedTrade],
    *,
    min_trade_count: int = 30,
) -> List[WalletMetrics]:
    grouped: dict[str, List[ClosedTrade]] = {}
    for trade in trades:
        grouped.setdefault(trade.wallet.lower(), []).append(trade)

    metrics: List[WalletMetrics] = []
    for wallet, wallet_trades in grouped.items():
        wallet_trades.sort(key=lambda t: t.closed_at_ts)
        n = len(wallet_trades)
        notionals = [max(t.entry_notional_usd, 0.0) for t in wallet_trades]
        pnls = [t.pnl_usd for t in wallet_trades]
        wins = sum(1 for t in wallet_trades if t.won)
        total_notional = sum(notionals)
        total_pnl = sum(pnls)

        returns = []
        for t in wallet_trades:
            notional = max(t.entry_notional_usd, 1e-9)
            returns.append(t.pnl_usd / notional)

        weather = [t for t in wallet_trades if t.category.lower() == "weather"]
        weather_wins = sum(1 for t in weather if t.won)
        weather_n = len(weather)
        weather_win_rate = weather_wins / weather_n if weather_n else 0.0

        avg_notional = mean(notionals) if notionals else 0.0
        median_notional = _median(notionals)
        win_rate = wins / n if n else 0.0
        roi = (total_pnl / total_notional) if total_notional > 0 else 0.0
        expectancy = mean(pnls) if pnls else 0.0

        ret_mean = mean(returns) if returns else 0.0
        ret_std = pstdev(returns) if len(returns) > 1 else 0.0
        sharpe_like = ret_mean / ret_std if ret_std > 1e-9 else 0.0
        max_dd = _max_drawdown_from_pnl(pnls)
        confidence = _confidence_weight(n, min_trade_count)

        # Composite score:
        # - prioritize outcome quality (win rate, ROI, weather specialization)
        # - penalize drawdowns
        # - dampen low-sample wallets via confidence
        base_score = (
            (win_rate * 0.45)
            + (max(min(roi, 2.0), -1.0) * 0.35)
            + (weather_win_rate * 0.15)
            + (max(min(sharpe_like, 5.0), -5.0) * 0.05)
        )
        drawdown_penalty = min(max_dd / max(total_notional, 1.0), 1.0) * 0.25
        final_score = (base_score - drawdown_penalty) * confidence

        metrics.append(
            WalletMetrics(
                wallet=wallet,
                trades=n,
                win_rate=win_rate,
                avg_notional_usd=avg_notional,
                median_notional_usd=median_notional,
                roi=roi,
                weather_win_rate=weather_win_rate,
                weather_trades=weather_n,
                sharpe_like=sharpe_like,
                max_drawdown_usd=max_dd,
                expectancy_usd=expectancy,
                confidence_score=confidence,
                final_score=final_score,
            )
        )

    return sorted(metrics, key=lambda m: m.final_score, reverse=True)


def filter_copy_candidates(
    metrics: Iterable[WalletMetrics],
    *,
    min_win_rate: float = 0.80,
    min_trades: int = 30,
    max_avg_notional_usd: float = 15.0,
    min_weather_win_rate: float = 0.0,
) -> List[WalletMetrics]:
    """
    Filters wallets for "small-size high hit-rate" copy trading.
    """
    out: List[WalletMetrics] = []
    for wallet in metrics:
        if wallet.trades < min_trades:
            continue
        if wallet.win_rate < min_win_rate:
            continue
        if wallet.avg_notional_usd > max_avg_notional_usd:
            continue
        if wallet.weather_trades > 0 and wallet.weather_win_rate < min_weather_win_rate:
            continue
        out.append(wallet)
    return out

