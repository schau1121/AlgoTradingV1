from datetime import date, datetime, timezone

import pytest

from algotrading.backtest import run_backtest
from algotrading.broker.types import OrderIntent, OrderSide
from algotrading.strategies.base import Strategy, StrategyContext
from algotrading.strategies.buy_hold import BuyAndHold


def _bar(d: date, close: float) -> dict:
    return {
        "timestamp": datetime(d.year, d.month, d.day, tzinfo=timezone.utc),
        "open": close,
        "high": close,
        "low": close,
        "close": close,
        "volume": 1_000,
    }


def _series(symbol: str, prices: list[tuple[date, float]]) -> dict[str, list[dict]]:
    return {symbol: [_bar(d, p) for d, p in prices]}


def test_buy_hold_holds_through_uptrend_and_marks_equity_correctly():
    # Three trading days: prices 100 → 110 → 121.
    bars = _series("SPY", [
        (date(2024, 1, 2), 100.0),
        (date(2024, 1, 3), 110.0),
        (date(2024, 1, 4), 121.0),
    ])
    report = run_backtest(
        strategy=BuyAndHold(allocation_fraction=1.0),
        universe=["SPY"],
        start=date(2024, 1, 2),
        end=date(2024, 1, 4),
        initial_cash=1_000.0,
        bars=bars,
    )

    # On day 1 (Jan 2), strategy sees no history → still issues a buy because
    # buy_hold doesn't require history. Fill at $100 close = 10 shares.
    assert len(report.trades) == 1
    assert report.trades[0].side == OrderSide.BUY
    assert report.trades[0].qty == pytest.approx(10.0)
    assert report.trades[0].price == 100.0

    # Day 1 EOD equity = 10 * 100 = 1000 (cash spent + reinvested).
    # Day 2 EOD equity = 10 * 110 = 1100.
    # Day 3 EOD equity = 10 * 121 = 1210.
    eq = [v for _, v in report.equity_curve]
    assert eq == pytest.approx([1_000.0, 1_100.0, 1_210.0])
    assert report.metrics.total_return_pct == pytest.approx(0.21)
    assert report.metrics.trade_count == 1
    assert report.metrics.win_rate is None  # no closing sells


class _NoopStrategy(Strategy):
    name = "noop"

    def generate_orders(self, ctx: StrategyContext) -> list[OrderIntent]:
        return []


def test_no_trades_means_equity_stays_at_initial_cash():
    bars = _series("SPY", [
        (date(2024, 1, 2), 100.0),
        (date(2024, 1, 3), 110.0),
    ])
    report = run_backtest(
        strategy=_NoopStrategy(),
        universe=["SPY"],
        start=date(2024, 1, 2),
        end=date(2024, 1, 3),
        initial_cash=1_000.0,
        bars=bars,
    )
    assert [v for _, v in report.equity_curve] == [1_000.0, 1_000.0]
    assert report.metrics.total_return_pct == 0.0
    assert report.metrics.trade_count == 0


class _SpyOnHistory(Strategy):
    """Records the lookback bars seen on each day to verify no look-ahead."""

    name = "spy_on_history"

    def __init__(self) -> None:
        self.seen: list[list[date]] = []

    def generate_orders(self, ctx: StrategyContext) -> list[OrderIntent]:
        bars = ctx.market_data.daily_bars("SPY", lookback_days=10)
        self.seen.append([b["timestamp"].date() for b in bars])
        return []


def test_strategy_never_sees_current_or_future_bars():
    days = [date(2024, 1, 2), date(2024, 1, 3), date(2024, 1, 4)]
    bars = _series("SPY", [(d, 100.0 + i) for i, d in enumerate(days)])
    spy = _SpyOnHistory()

    run_backtest(
        strategy=spy,
        universe=["SPY"],
        start=days[0],
        end=days[-1],
        initial_cash=1_000.0,
        bars=bars,
    )

    # Day 0: nothing yet. Day 1: only day-0 bar. Day 2: days 0+1.
    assert spy.seen == [[], [days[0]], [days[0], days[1]]]


def test_raises_when_universe_has_no_bars_in_range():
    bars = _series("SPY", [(date(2024, 1, 2), 100.0)])
    with pytest.raises(ValueError, match="No trading days"):
        run_backtest(
            strategy=BuyAndHold(),
            universe=["SPY"],
            start=date(2025, 1, 1),
            end=date(2025, 1, 5),
            initial_cash=1_000.0,
            bars=bars,
        )


def test_raises_when_start_after_end():
    with pytest.raises(ValueError, match="must be <="):
        run_backtest(
            strategy=BuyAndHold(),
            universe=["SPY"],
            start=date(2024, 2, 1),
            end=date(2024, 1, 1),
            initial_cash=1_000.0,
            bars={"SPY": []},
        )
