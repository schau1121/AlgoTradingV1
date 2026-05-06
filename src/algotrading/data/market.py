from __future__ import annotations

from datetime import datetime, timedelta, timezone

from alpaca.data.historical import StockHistoricalDataClient
from alpaca.data.requests import StockBarsRequest, StockLatestQuoteRequest
from alpaca.data.timeframe import TimeFrame


def _bar_to_dict(b) -> dict:
    return {
        "timestamp": b.timestamp,
        "open": float(b.open),
        "high": float(b.high),
        "low": float(b.low),
        "close": float(b.close),
        "volume": int(b.volume),
    }


class MarketData:
    """Market data fetcher backed by Alpaca's free historical/latest endpoints."""

    def __init__(self, api_key: str, secret_key: str) -> None:
        self._client = StockHistoricalDataClient(api_key, secret_key)

    def latest_quote(self, symbol: str) -> dict:
        req = StockLatestQuoteRequest(symbol_or_symbols=symbol)
        quotes = self._client.get_stock_latest_quote(req)
        q = quotes[symbol]
        return {
            "symbol": symbol,
            "bid_price": float(q.bid_price or 0),
            "ask_price": float(q.ask_price or 0),
            "timestamp": q.timestamp,
        }

    def daily_bars(self, symbol: str, lookback_days: int = 30) -> list[dict]:
        end = datetime.now(timezone.utc)
        start = end - timedelta(days=lookback_days)
        return self.bars_between(symbol, start, end)

    def bars_between(self, symbol: str, start: datetime, end: datetime) -> list[dict]:
        req = StockBarsRequest(
            symbol_or_symbols=symbol,
            timeframe=TimeFrame.Day,
            start=start,
            end=end,
        )
        bars = self._client.get_stock_bars(req)
        return [_bar_to_dict(b) for b in bars[symbol]]
