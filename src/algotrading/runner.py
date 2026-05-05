from __future__ import annotations

from dataclasses import dataclass

from algotrading.broker import AlpacaBroker
from algotrading.config import Settings
from algotrading.data import MarketData
from algotrading.logging import get_logger
from algotrading.metrics import (
    init_db,
    record_daily_snapshot,
    record_run_end,
    record_run_start,
    record_trade,
)
from algotrading.strategies import Strategy, StrategyContext, get_strategy

log = get_logger(__name__)


@dataclass
class RunReport:
    run_id: int
    strategy: str
    dry_run: bool
    orders_submitted: int
    snapshot_id: int | None
    equity: float


def run_daily(settings: Settings, *, dry_run: bool = False, strategy_name: str | None = None) -> RunReport:
    """Top-of-day flow: snapshot account, ask strategy for orders, submit, snapshot again.

    Idempotent on the snapshot side (one row per date, replaced on re-run). Trade
    inserts are also idempotent via the broker_order_id unique constraint.
    """
    api_key, secret_key = settings.require_alpaca_credentials()
    init_db(settings.db_path)
    strategy_name = strategy_name or settings.default_strategy
    strategy: Strategy = get_strategy(strategy_name)()

    run_id = record_run_start(settings.db_path, strategy=strategy_name, dry_run=dry_run)
    log.info("run.start", run_id=run_id, strategy=strategy_name, dry_run=dry_run)

    try:
        broker = AlpacaBroker(
            api_key=api_key,
            secret_key=secret_key,
            paper=settings.alpaca_paper,
        )
        market_data = MarketData(api_key=api_key, secret_key=secret_key)

        account = broker.get_account()
        positions = broker.get_positions()
        log.info(
            "run.account",
            equity=account.equity,
            cash=account.cash,
            positions=len(positions),
        )

        ctx = StrategyContext(
            account=account,
            positions=positions,
            market_data=market_data,
            universe=settings.universe,
        )
        intents = strategy.generate_orders(ctx)
        log.info("run.intents", count=len(intents), strategy=strategy_name)

        orders_submitted = 0
        if dry_run:
            for intent in intents:
                log.info(
                    "run.dry_run.skip",
                    symbol=intent.symbol,
                    side=intent.side.value,
                    notional=intent.notional,
                    qty=intent.qty,
                )
        else:
            for intent in intents:
                try:
                    result = broker.submit_order(intent)
                    record_trade(
                        settings.db_path,
                        strategy=strategy_name,
                        intent_notional=intent.notional,
                        result=result,
                    )
                    orders_submitted += 1
                except Exception:
                    log.exception("run.order.failed", symbol=intent.symbol)

            # Re-fetch after submitting so the snapshot reflects post-trade state.
            account = broker.get_account()
            positions = broker.get_positions()

        snapshot_id = record_daily_snapshot(
            settings.db_path, account=account, positions=positions
        )

        record_run_end(
            settings.db_path,
            run_id,
            status="success",
            orders_submitted=orders_submitted,
        )
        log.info(
            "run.end",
            run_id=run_id,
            orders_submitted=orders_submitted,
            equity=account.equity,
        )
        return RunReport(
            run_id=run_id,
            strategy=strategy_name,
            dry_run=dry_run,
            orders_submitted=orders_submitted,
            snapshot_id=snapshot_id,
            equity=account.equity,
        )
    except Exception as exc:
        record_run_end(
            settings.db_path, run_id, status="error", error_message=str(exc)
        )
        log.exception("run.failed", run_id=run_id)
        raise
