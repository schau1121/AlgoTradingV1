from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from typing import Protocol

from algotrading.backtest.broker import SimBroker, SimTrade
from algotrading.backtest.data import SimMarketData
from algotrading.backtest.metrics import BacktestMetrics, summarize
from algotrading.logging import get_logger
from algotrading.strategies import Strategy, StrategyContext

log = get_logger(__name__)


class BarFetcher(Protocol):
    def bars_between(self, symbol: str, start: datetime, end: datetime) -> list[dict]:
        ...


@dataclass
class BacktestReport:
    strategy: str
    universe: list[str]
    start: date
    end: date
    initial_cash: float
    final_equity: float
    equity_curve: list[tuple[date, float]]
    trades: list[SimTrade]
    metrics: BacktestMetrics


def _to_utc_dt(d: date, end_of_day: bool = False) -> datetime:
    t = time.max if end_of_day else time.min
    return datetime.combine(d, t, tzinfo=timezone.utc)


def _load_bars(
    fetcher: BarFetcher,
    universe: list[str],
    fetch_start: date,
    fetch_end: date,
) -> dict[str, list[dict]]:
    bars: dict[str, list[dict]] = {}
    for symbol in universe:
        bars[symbol] = fetcher.bars_between(
            symbol,
            _to_utc_dt(fetch_start),
            _to_utc_dt(fetch_end, end_of_day=True),
        )
    return bars


def run_backtest(
    *,
    strategy: Strategy,
    universe: list[str],
    start: date,
    end: date,
    initial_cash: float,
    bar_fetcher: BarFetcher | None = None,
    bars: dict[str, list[dict]] | None = None,
    warmup_days: int = 0,
) -> BacktestReport:
    """Run `strategy` over `[start, end]` against bars for `universe`.

    Either supply pre-loaded `bars` or a `bar_fetcher` (typically `MarketData`).
    Tests use `bars`; the CLI uses `bar_fetcher`.

    Fill model (intentionally naive):
      - On day T the strategy sees only bars dated < T (no look-ahead).
      - Intents fill at T's close. Symbols with no bar on T are skipped.
      - End-of-day equity uses each symbol's last close on or before T.
    """
    if start > end:
        raise ValueError(f"start ({start}) must be <= end ({end})")
    if not universe:
        raise ValueError("universe must contain at least one symbol")

    if bars is None:
        if bar_fetcher is None:
            raise ValueError("Either `bars` or `bar_fetcher` is required")
        fetch_start = start - timedelta(days=warmup_days)
        bars = _load_bars(bar_fetcher, universe, fetch_start, end)

    sim_market = SimMarketData(bars, current_date=start)
    sim_broker = SimBroker(initial_cash=initial_cash)

    all_days = sim_market.trading_days()
    sim_days = [d for d in all_days if start <= d <= end]
    if not sim_days:
        raise ValueError(
            f"No trading days found in [{start}, {end}] for universe {universe}. "
            "Check that the date range overlaps with available bars."
        )

    log.info(
        "backtest.start",
        strategy=strategy.name,
        universe=universe,
        start=str(sim_days[0]),
        end=str(sim_days[-1]),
        days=len(sim_days),
        warmup_days=warmup_days,
    )

    equity_curve: list[tuple[date, float]] = []
    for day in sim_days:
        sim_market.current_date = day

        mark_pre = {
            sym: sim_market.last_close_on_or_before(sym, day - timedelta(days=1))
            or sim_market.close_on(sym, day)
            or 0.0
            for sym in universe
        }
        ctx = StrategyContext(
            account=sim_broker.get_account(mark_pre),
            positions=sim_broker.get_positions(mark_pre),
            market_data=sim_market,
            universe=universe,
        )

        intents = strategy.generate_orders(ctx)
        for intent in intents:
            fill_price = sim_market.close_on(intent.symbol, day)
            if fill_price is None:
                log.debug(
                    "backtest.skip_intent.no_bar",
                    symbol=intent.symbol,
                    date=str(day),
                )
                continue
            sim_broker.submit_order(intent, fill_price=fill_price, on_date=day)

        eod_mark = {
            sym: sim_market.last_close_on_or_before(sym, day)
            or mark_pre[sym]
            for sym in universe
        }
        equity = sim_broker.get_account(eod_mark).equity
        equity_curve.append((day, equity))

    metrics = summarize(equity_curve, sim_broker.trades, initial_cash=initial_cash)
    final_equity = equity_curve[-1][1]
    log.info(
        "backtest.end",
        final_equity=final_equity,
        total_return_pct=metrics.total_return_pct,
        trades=metrics.trade_count,
    )
    return BacktestReport(
        strategy=strategy.name,
        universe=universe,
        start=sim_days[0],
        end=sim_days[-1],
        initial_cash=initial_cash,
        final_equity=final_equity,
        equity_curve=equity_curve,
        trades=sim_broker.trades,
        metrics=metrics,
    )
