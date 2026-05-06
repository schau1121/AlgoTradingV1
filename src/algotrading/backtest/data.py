from __future__ import annotations

from bisect import bisect_left
from datetime import date, datetime, timezone


def _bar_date(bar: dict) -> date:
    ts = bar["timestamp"]
    if isinstance(ts, datetime):
        return ts.astimezone(timezone.utc).date() if ts.tzinfo else ts.date()
    if isinstance(ts, date):
        return ts
    raise TypeError(f"Unexpected bar timestamp type: {type(ts)!r}")


class SimMarketData:
    """Read-only market data view used during a backtest.

    Wraps a pre-loaded set of daily bars (one sorted list per symbol) and
    exposes them through the same `daily_bars()` surface as `MarketData`.

    The crucial property: bars dated on or after `current_date` are hidden,
    so a strategy cannot peek at the very bar it is about to trade on.
    Advance the cursor by assigning a new `current_date`.
    """

    def __init__(self, bars: dict[str, list[dict]], current_date: date) -> None:
        self._bars: dict[str, list[dict]] = {
            symbol: sorted(rows, key=_bar_date) for symbol, rows in bars.items()
        }
        self._dates: dict[str, list[date]] = {
            symbol: [_bar_date(b) for b in rows] for symbol, rows in self._bars.items()
        }
        self.current_date: date = current_date

    def daily_bars(self, symbol: str, lookback_days: int = 30) -> list[dict]:
        rows = self._bars.get(symbol, [])
        dates = self._dates.get(symbol, [])
        if not rows:
            return []
        cutoff_idx = bisect_left(dates, self.current_date)
        visible = rows[:cutoff_idx]
        if lookback_days <= 0 or not visible:
            return visible
        return visible[-lookback_days:]

    def close_on(self, symbol: str, day: date) -> float | None:
        """Return the close price for `symbol` on `day`, or None if no bar."""
        dates = self._dates.get(symbol, [])
        if not dates:
            return None
        idx = bisect_left(dates, day)
        if idx == len(dates) or dates[idx] != day:
            return None
        return float(self._bars[symbol][idx]["close"])

    def last_close_on_or_before(self, symbol: str, day: date) -> float | None:
        """Most recent close at or before `day`. Used for marking equity."""
        dates = self._dates.get(symbol, [])
        if not dates:
            return None
        idx = bisect_left(dates, day)
        if idx < len(dates) and dates[idx] == day:
            return float(self._bars[symbol][idx]["close"])
        if idx == 0:
            return None
        return float(self._bars[symbol][idx - 1]["close"])

    def trading_days(self) -> list[date]:
        """Union of all bar dates across loaded symbols, ascending."""
        seen: set[date] = set()
        for ds in self._dates.values():
            seen.update(ds)
        return sorted(seen)
