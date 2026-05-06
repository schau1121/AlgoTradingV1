from __future__ import annotations

import json
import sys
from datetime import date, datetime

import typer

from algotrading.config import load_settings
from algotrading.data import MarketData
from algotrading.logging import configure_logging
from algotrading.metrics import init_db
from algotrading.metrics.queries import (
    latest_snapshot,
    recent_runs,
    recent_trades,
    snapshots,
)
from algotrading.runner import run_daily
from algotrading.strategies import REGISTRY, get_strategy

app = typer.Typer(
    no_args_is_help=True,
    add_completion=False,
    pretty_exceptions_enable=False,
    help="AlgoTradingV1 CLI",
)


def _bootstrap():
    settings = load_settings()
    configure_logging(level=settings.log_level, json_output=settings.log_json)
    return settings


@app.command()
def run(
    dry_run: bool = typer.Option(False, "--dry-run", help="Skip order submission"),
    strategy: str = typer.Option(None, "--strategy", "-s", help="Strategy to run"),
) -> None:
    """Execute today's run: snapshot account, generate orders, submit, snapshot again."""
    settings = _bootstrap()
    try:
        report = run_daily(settings, dry_run=dry_run, strategy_name=strategy)
    except RuntimeError as e:
        typer.echo(f"error: {e}", err=True)
        raise typer.Exit(code=1) from None
    typer.echo(
        f"run_id={report.run_id} strategy={report.strategy} "
        f"orders_submitted={report.orders_submitted} equity={report.equity:.2f} "
        f"dry_run={report.dry_run}"
    )


@app.command("init-db")
def init_db_cmd() -> None:
    """Create the SQLite database and tables (idempotent)."""
    settings = _bootstrap()
    init_db(settings.db_path)
    typer.echo(f"Database ready at {settings.db_path}")


@app.command("strategies")
def list_strategies() -> None:
    """List registered strategies."""
    for name in sorted(REGISTRY):
        typer.echo(name)


@app.command()
def status() -> None:
    """Print the latest snapshot."""
    settings = _bootstrap()
    snap = latest_snapshot(settings.db_path)
    if snap is None:
        typer.echo("No snapshots recorded yet. Run `algotrading run` first.")
        raise typer.Exit(code=1)
    typer.echo(json.dumps(snap, indent=2, default=str))


@app.command()
def history(
    limit: int = typer.Option(30, "--limit", "-n"),
) -> None:
    """Print recent daily snapshots as JSON."""
    settings = _bootstrap()
    rows = snapshots(settings.db_path, limit=limit)
    typer.echo(json.dumps(rows, indent=2, default=str))


@app.command()
def trades(
    limit: int = typer.Option(50, "--limit", "-n"),
) -> None:
    """Print recent trades as JSON."""
    settings = _bootstrap()
    rows = recent_trades(settings.db_path, limit=limit)
    typer.echo(json.dumps(rows, indent=2, default=str))


@app.command()
def runs(
    limit: int = typer.Option(20, "--limit", "-n"),
) -> None:
    """Print recent runs as JSON."""
    settings = _bootstrap()
    rows = recent_runs(settings.db_path, limit=limit)
    typer.echo(json.dumps(rows, indent=2, default=str))


def _parse_iso_date(value: str, label: str) -> date:
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError as e:
        raise typer.BadParameter(f"{label} must be YYYY-MM-DD") from e


def _fmt_pct(x: float | None) -> str:
    return "n/a" if x is None else f"{x * 100:+.2f}%"


def _fmt_optional(x: float | None, places: int = 3) -> str:
    return "n/a" if x is None else f"{x:.{places}f}"


@app.command()
def backtest(
    strategy: str = typer.Option(..., "--strategy", "-s", help="Strategy name"),
    start: str = typer.Option(..., "--start", help="Start date (YYYY-MM-DD)"),
    end: str = typer.Option(..., "--end", help="End date (YYYY-MM-DD)"),
    capital: float = typer.Option(10_000.0, "--capital", help="Initial cash"),
    warmup_days: int = typer.Option(
        0,
        "--warmup-days",
        help="Calendar days of bars to load before --start (lets indicators warm up)",
    ),
    symbol: list[str] = typer.Option(
        None,
        "--symbol",
        help="Override universe; repeat for multiple symbols",
    ),
    json_output: bool = typer.Option(False, "--json", help="Emit JSON instead of pretty text"),
) -> None:
    """Replay a strategy against historical bars and report performance."""
    from algotrading.backtest import run_backtest

    settings = _bootstrap()
    api_key, secret_key = settings.require_alpaca_credentials()
    start_date = _parse_iso_date(start, "--start")
    end_date = _parse_iso_date(end, "--end")
    universe = list(symbol) if symbol else settings.universe

    try:
        strat_cls = get_strategy(strategy)
    except KeyError as e:
        raise typer.BadParameter(str(e)) from None

    market_data = MarketData(api_key=api_key, secret_key=secret_key)
    try:
        report = run_backtest(
            strategy=strat_cls(),
            universe=universe,
            start=start_date,
            end=end_date,
            initial_cash=capital,
            bar_fetcher=market_data,
            warmup_days=warmup_days,
        )
    except ValueError as e:
        typer.echo(f"error: {e}", err=True)
        raise typer.Exit(code=1) from None

    if json_output:
        payload = {
            "strategy": report.strategy,
            "universe": report.universe,
            "start": report.start.isoformat(),
            "end": report.end.isoformat(),
            "initial_cash": report.initial_cash,
            "final_equity": report.final_equity,
            "metrics": {
                "total_return_pct": report.metrics.total_return_pct,
                "annualized_sharpe": report.metrics.annualized_sharpe,
                "max_drawdown_pct": report.metrics.max_drawdown_pct,
                "trade_count": report.metrics.trade_count,
                "closed_trades": report.metrics.closed_trades,
                "win_rate": report.metrics.win_rate,
            },
            "equity_curve": [
                {"date": d.isoformat(), "equity": eq} for d, eq in report.equity_curve
            ],
            "trades": [
                {
                    "date": t.date.isoformat(),
                    "symbol": t.symbol,
                    "side": t.side.value,
                    "qty": t.qty,
                    "price": t.price,
                    "notional": t.notional,
                    "realized_pnl": t.realized_pnl,
                }
                for t in report.trades
            ],
        }
        typer.echo(json.dumps(payload, indent=2))
        return

    m = report.metrics
    typer.echo(f"Backtest: {report.strategy} on {','.join(report.universe)}")
    typer.echo(f"  Period:           {report.start} → {report.end}")
    typer.echo(f"  Initial cash:     ${report.initial_cash:,.2f}")
    typer.echo(f"  Final equity:     ${report.final_equity:,.2f}")
    typer.echo(f"  Total return:     {_fmt_pct(m.total_return_pct)}")
    typer.echo(f"  Annualized Sharpe:{_fmt_optional(m.annualized_sharpe):>9}")
    typer.echo(f"  Max drawdown:     -{m.max_drawdown_pct * 100:.2f}%")
    typer.echo(f"  Trades:           {m.trade_count} ({m.closed_trades} closing)")
    win_str = "n/a" if m.win_rate is None else f"{m.win_rate * 100:.1f}%"
    typer.echo(f"  Win rate:         {win_str}")


def main() -> int:
    try:
        app()
        return 0
    except SystemExit as e:
        return int(e.code) if isinstance(e.code, int) else 1
    except Exception as e:
        sys.stderr.write(f"error: {e}\n")
        return 1


if __name__ == "__main__":
    sys.exit(main())
