from __future__ import annotations

import json
import sys

import typer

from algotrading.config import load_settings
from algotrading.logging import configure_logging
from algotrading.metrics import init_db
from algotrading.metrics.queries import (
    latest_snapshot,
    recent_runs,
    recent_trades,
    snapshots,
)
from algotrading.runner import run_daily
from algotrading.strategies import REGISTRY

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
