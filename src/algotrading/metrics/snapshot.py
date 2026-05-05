from __future__ import annotations

import sqlite3
from datetime import date, datetime, timezone
from pathlib import Path

from algotrading.broker.types import AccountSnapshot, OrderResult, Position
from algotrading.metrics.db import connect, transaction


def _utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def record_run_start(db_path: Path, strategy: str, dry_run: bool) -> int:
    with connect(db_path) as conn, transaction(conn) as tx:
        cur = tx.execute(
            "INSERT INTO runs (strategy, dry_run, started_at) VALUES (?, ?, ?)",
            (strategy, int(dry_run), _utcnow_iso()),
        )
        return cur.lastrowid


def record_run_end(
    db_path: Path,
    run_id: int,
    *,
    status: str,
    orders_submitted: int = 0,
    error_message: str | None = None,
) -> None:
    with connect(db_path) as conn, transaction(conn) as tx:
        tx.execute(
            """
            UPDATE runs
               SET ended_at = ?, status = ?, orders_submitted = ?, error_message = ?
             WHERE id = ?
            """,
            (_utcnow_iso(), status, orders_submitted, error_message, run_id),
        )


def record_trade(db_path: Path, *, strategy: str, intent_notional: float | None, result: OrderResult) -> None:
    with connect(db_path) as conn, transaction(conn) as tx:
        tx.execute(
            """
            INSERT OR IGNORE INTO trades (
                broker_order_id, client_order_id, strategy, symbol, side,
                qty, notional, filled_qty, filled_avg_price, status,
                submitted_at, filled_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                result.broker_order_id,
                result.client_order_id,
                strategy,
                result.symbol,
                result.side.value,
                result.qty,
                intent_notional,
                result.filled_qty,
                result.filled_avg_price,
                result.status,
                result.submitted_at.isoformat() if result.submitted_at else None,
                result.filled_at.isoformat() if result.filled_at else None,
            ),
        )


def record_daily_snapshot(
    db_path: Path,
    *,
    account: AccountSnapshot,
    positions: list[Position],
    snapshot_date: date | None = None,
) -> int:
    snapshot_date = snapshot_date or datetime.now(timezone.utc).date()
    iso_date = snapshot_date.isoformat()

    with connect(db_path) as conn, transaction(conn) as tx:
        prior = _previous_snapshot(tx, iso_date)
        first = _first_snapshot(tx)

        day_pnl: float | None = None
        day_pnl_pct: float | None = None
        if prior is not None:
            day_pnl = account.equity - prior["equity"]
            day_pnl_pct = (day_pnl / prior["equity"]) if prior["equity"] else None

        cumulative_pnl: float | None = None
        cumulative_pnl_pct: float | None = None
        if first is not None:
            cumulative_pnl = account.equity - first["equity"]
            cumulative_pnl_pct = (
                (cumulative_pnl / first["equity"]) if first["equity"] else None
            )

        cur = tx.execute(
            """
            INSERT INTO daily_snapshots (
                date, equity, cash, buying_power,
                long_market_value, short_market_value, position_count,
                day_pnl, day_pnl_pct, cumulative_pnl, cumulative_pnl_pct
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(date) DO UPDATE SET
                equity = excluded.equity,
                cash = excluded.cash,
                buying_power = excluded.buying_power,
                long_market_value = excluded.long_market_value,
                short_market_value = excluded.short_market_value,
                position_count = excluded.position_count,
                day_pnl = excluded.day_pnl,
                day_pnl_pct = excluded.day_pnl_pct,
                cumulative_pnl = excluded.cumulative_pnl,
                cumulative_pnl_pct = excluded.cumulative_pnl_pct
            """,
            (
                iso_date,
                account.equity,
                account.cash,
                account.buying_power,
                account.long_market_value,
                account.short_market_value,
                len(positions),
                day_pnl,
                day_pnl_pct,
                cumulative_pnl,
                cumulative_pnl_pct,
            ),
        )
        snapshot_id = cur.lastrowid or _snapshot_id_for_date(tx, iso_date)
        # Replace any existing position rows for an idempotent re-run on the same day.
        tx.execute("DELETE FROM position_snapshots WHERE snapshot_id = ?", (snapshot_id,))
        tx.executemany(
            """
            INSERT INTO position_snapshots (
                snapshot_id, symbol, qty, avg_entry_price, current_price,
                market_value, unrealized_pnl, unrealized_pnl_pct
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    snapshot_id,
                    p.symbol,
                    p.qty,
                    p.avg_entry_price,
                    p.current_price,
                    p.market_value,
                    p.unrealized_pnl,
                    p.unrealized_pnl_pct,
                )
                for p in positions
            ],
        )
        return snapshot_id


def _previous_snapshot(conn: sqlite3.Connection, current_date: str) -> sqlite3.Row | None:
    cur = conn.execute(
        "SELECT * FROM daily_snapshots WHERE date < ? ORDER BY date DESC LIMIT 1",
        (current_date,),
    )
    return cur.fetchone()


def _first_snapshot(conn: sqlite3.Connection) -> sqlite3.Row | None:
    cur = conn.execute("SELECT * FROM daily_snapshots ORDER BY date ASC LIMIT 1")
    return cur.fetchone()


def _snapshot_id_for_date(conn: sqlite3.Connection, iso_date: str) -> int:
    cur = conn.execute("SELECT id FROM daily_snapshots WHERE date = ?", (iso_date,))
    row = cur.fetchone()
    if row is None:
        raise RuntimeError(f"No snapshot row for {iso_date}")
    return row["id"]
