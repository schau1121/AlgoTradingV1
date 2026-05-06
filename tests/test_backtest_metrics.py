import math
from datetime import date, timedelta

import pytest

from algotrading.backtest.broker import SimTrade
from algotrading.backtest.metrics import TRADING_DAYS_PER_YEAR, summarize
from algotrading.broker.types import OrderSide


def _curve(values: list[float], start: date = date(2024, 1, 2)) -> list[tuple[date, float]]:
    return [(start + timedelta(days=i), v) for i, v in enumerate(values)]


def test_total_return_over_flat_then_up_curve():
    metrics = summarize(_curve([100, 110, 121]), [], initial_cash=100)
    assert metrics.total_return_pct == pytest.approx(0.21)


def test_max_drawdown_pct_handles_peak_then_trough():
    # Peak at 120, trough at 90 → 25% drawdown.
    metrics = summarize(_curve([100, 120, 90, 110]), [], initial_cash=100)
    assert metrics.max_drawdown_pct == pytest.approx(0.25)


def test_max_drawdown_zero_for_monotonic_up_curve():
    metrics = summarize(_curve([100, 101, 102, 103]), [], initial_cash=100)
    assert metrics.max_drawdown_pct == pytest.approx(0.0)


def test_sharpe_is_none_when_returns_have_zero_variance():
    metrics = summarize(_curve([100, 100, 100]), [], initial_cash=100)
    assert metrics.annualized_sharpe is None


def test_sharpe_matches_manual_computation():
    # Two daily returns: +10%, then -10%/110 ≈ -9.09%.
    metrics = summarize(_curve([100, 110, 100]), [], initial_cash=100)
    r1 = 0.10
    r2 = 100 / 110 - 1
    mean = (r1 + r2) / 2
    var = ((r1 - mean) ** 2 + (r2 - mean) ** 2) / 2
    expected = mean / math.sqrt(var) * math.sqrt(TRADING_DAYS_PER_YEAR)
    assert metrics.annualized_sharpe == pytest.approx(expected)


def test_win_rate_is_none_when_no_sells():
    trades = [
        SimTrade(
            date=date(2024, 1, 2),
            symbol="SPY",
            side=OrderSide.BUY,
            qty=1,
            price=100,
            notional=100,
        )
    ]
    metrics = summarize(_curve([100, 110]), trades, initial_cash=100)
    assert metrics.closed_trades == 0
    assert metrics.win_rate is None
    assert metrics.trade_count == 1


def test_win_rate_counts_realized_pnl_on_sells():
    trades = [
        SimTrade(date(2024, 1, 2), "SPY", OrderSide.BUY, 10, 100, 1000),
        SimTrade(date(2024, 1, 3), "SPY", OrderSide.SELL, 5, 110, 550, realized_pnl=50),
        SimTrade(date(2024, 1, 4), "SPY", OrderSide.SELL, 5, 90, 450, realized_pnl=-50),
    ]
    metrics = summarize(_curve([1000, 1050, 950]), trades, initial_cash=1000)
    assert metrics.closed_trades == 2
    assert metrics.win_rate == pytest.approx(0.5)
