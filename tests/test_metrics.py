from datetime import date, datetime, timezone
from pathlib import Path

import pytest

from algotrading.broker.types import (
    AccountSnapshot,
    OrderResult,
    OrderSide,
    Position,
)
from algotrading.metrics import (
    init_db,
    record_daily_snapshot,
    record_run_end,
    record_run_start,
    record_trade,
)
from algotrading.metrics.queries import latest_snapshot, recent_runs, recent_trades


@pytest.fixture
def db_path(tmp_path: Path) -> Path:
    p = tmp_path / "test.db"
    init_db(p)
    return p


def _account(equity: float = 100_000.0) -> AccountSnapshot:
    return AccountSnapshot(
        equity=equity,
        cash=equity,
        buying_power=equity * 2,
        long_market_value=0.0,
        short_market_value=0.0,
        portfolio_value=equity,
    )


def test_daily_snapshot_pnl_deltas(db_path: Path) -> None:
    record_daily_snapshot(
        db_path, account=_account(100_000), positions=[], snapshot_date=date(2026, 5, 1)
    )
    record_daily_snapshot(
        db_path, account=_account(101_500), positions=[], snapshot_date=date(2026, 5, 2)
    )
    snap = latest_snapshot(db_path)
    assert snap is not None
    assert snap["equity"] == 101_500
    assert snap["day_pnl"] == 1500
    assert snap["cumulative_pnl"] == 1500
    assert snap["day_pnl_pct"] == pytest.approx(0.015)


def test_snapshot_idempotent_on_same_date(db_path: Path) -> None:
    record_daily_snapshot(
        db_path, account=_account(100_000), positions=[], snapshot_date=date(2026, 5, 1)
    )
    pos = [
        Position(
            symbol="SPY",
            qty=10,
            avg_entry_price=400,
            current_price=410,
            market_value=4100,
            unrealized_pnl=100,
            unrealized_pnl_pct=0.025,
        )
    ]
    record_daily_snapshot(
        db_path, account=_account(104_100), positions=pos, snapshot_date=date(2026, 5, 1)
    )
    snap = latest_snapshot(db_path)
    assert snap["equity"] == 104_100
    assert snap["position_count"] == 1


def test_record_trade_is_idempotent(db_path: Path) -> None:
    result = OrderResult(
        broker_order_id="abc-123",
        client_order_id=None,
        symbol="SPY",
        side=OrderSide.BUY,
        qty=None,
        filled_qty=2.5,
        filled_avg_price=400.0,
        status="filled",
        submitted_at=datetime.now(timezone.utc),
        filled_at=datetime.now(timezone.utc),
    )
    record_trade(db_path, strategy="buy_hold", intent_notional=1000.0, result=result)
    record_trade(db_path, strategy="buy_hold", intent_notional=1000.0, result=result)
    assert len(recent_trades(db_path)) == 1


def test_run_lifecycle(db_path: Path) -> None:
    run_id = record_run_start(db_path, strategy="buy_hold", dry_run=True)
    record_run_end(db_path, run_id, status="success", orders_submitted=2)
    runs = recent_runs(db_path)
    assert len(runs) == 1
    assert runs[0]["status"] == "success"
    assert runs[0]["orders_submitted"] == 2
    assert runs[0]["dry_run"] == 1
