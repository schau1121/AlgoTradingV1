from datetime import date, datetime, timezone

from algotrading.backtest.data import SimMarketData


def _bar(d: date, close: float) -> dict:
    return {
        "timestamp": datetime(d.year, d.month, d.day, tzinfo=timezone.utc),
        "open": close,
        "high": close,
        "low": close,
        "close": close,
        "volume": 1_000,
    }


def _series() -> dict[str, list[dict]]:
    return {
        "SPY": [
            _bar(date(2024, 1, 2), 100.0),
            _bar(date(2024, 1, 3), 101.0),
            _bar(date(2024, 1, 4), 102.0),
            _bar(date(2024, 1, 5), 103.0),
        ]
    }


def test_daily_bars_hides_current_and_future_dates():
    md = SimMarketData(_series(), current_date=date(2024, 1, 4))
    bars = md.daily_bars("SPY", lookback_days=10)
    assert [b["close"] for b in bars] == [100.0, 101.0]


def test_daily_bars_respects_lookback_window():
    md = SimMarketData(_series(), current_date=date(2024, 1, 5))
    bars = md.daily_bars("SPY", lookback_days=2)
    assert [b["close"] for b in bars] == [101.0, 102.0]


def test_daily_bars_empty_before_first_bar():
    md = SimMarketData(_series(), current_date=date(2024, 1, 2))
    assert md.daily_bars("SPY") == []


def test_close_on_returns_exact_match_or_none():
    md = SimMarketData(_series(), current_date=date(2024, 1, 5))
    assert md.close_on("SPY", date(2024, 1, 3)) == 101.0
    assert md.close_on("SPY", date(2024, 1, 6)) is None


def test_last_close_on_or_before_falls_back_to_prior_day():
    md = SimMarketData(_series(), current_date=date(2024, 1, 5))
    # Saturday between two trading days — falls back to the most recent prior close.
    assert md.last_close_on_or_before("SPY", date(2024, 1, 6)) == 103.0
    # Before any bar exists.
    assert md.last_close_on_or_before("SPY", date(2024, 1, 1)) is None


def test_trading_days_unions_across_symbols():
    bars = {
        "A": [_bar(date(2024, 1, 2), 1.0), _bar(date(2024, 1, 4), 1.0)],
        "B": [_bar(date(2024, 1, 3), 1.0), _bar(date(2024, 1, 4), 1.0)],
    }
    md = SimMarketData(bars, current_date=date(2024, 1, 1))
    assert md.trading_days() == [
        date(2024, 1, 2),
        date(2024, 1, 3),
        date(2024, 1, 4),
    ]
