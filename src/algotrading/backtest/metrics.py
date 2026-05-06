from __future__ import annotations

import math
import statistics
from dataclasses import dataclass
from datetime import date

from algotrading.backtest.broker import SimTrade
from algotrading.broker.types import OrderSide

TRADING_DAYS_PER_YEAR = 252


@dataclass(frozen=True)
class BacktestMetrics:
    total_return_pct: float
    annualized_sharpe: float | None
    max_drawdown_pct: float
    trade_count: int
    closed_trades: int
    win_rate: float | None


def _daily_returns(equity_curve: list[tuple[date, float]]) -> list[float]:
    out: list[float] = []
    for prev, curr in zip(equity_curve, equity_curve[1:]):
        prev_eq = prev[1]
        if prev_eq <= 0:
            continue
        out.append(curr[1] / prev_eq - 1.0)
    return out


def _annualized_sharpe(daily_returns: list[float]) -> float | None:
    if len(daily_returns) < 2:
        return None
    sd = statistics.pstdev(daily_returns)
    if sd == 0:
        return None
    return statistics.mean(daily_returns) / sd * math.sqrt(TRADING_DAYS_PER_YEAR)


def _max_drawdown_pct(equity_curve: list[tuple[date, float]]) -> float:
    """Largest peak-to-trough decline as a positive fraction (0.25 == 25%)."""
    peak = -math.inf
    worst = 0.0
    for _, eq in equity_curve:
        if eq > peak:
            peak = eq
        if peak > 0:
            dd = (peak - eq) / peak
            if dd > worst:
                worst = dd
    return worst


def _win_rate(trades: list[SimTrade]) -> tuple[int, float | None]:
    sells = [t for t in trades if t.side == OrderSide.SELL]
    if not sells:
        return 0, None
    wins = sum(1 for t in sells if t.realized_pnl > 0)
    return len(sells), wins / len(sells)


def summarize(
    equity_curve: list[tuple[date, float]],
    trades: list[SimTrade],
    *,
    initial_cash: float,
) -> BacktestMetrics:
    if not equity_curve:
        raise ValueError("equity_curve is empty")
    final_equity = equity_curve[-1][1]
    total_return_pct = (final_equity / initial_cash - 1.0) if initial_cash else 0.0

    closed, win_rate = _win_rate(trades)
    return BacktestMetrics(
        total_return_pct=total_return_pct,
        annualized_sharpe=_annualized_sharpe(_daily_returns(equity_curve)),
        max_drawdown_pct=_max_drawdown_pct(equity_curve),
        trade_count=len(trades),
        closed_trades=closed,
        win_rate=win_rate,
    )
