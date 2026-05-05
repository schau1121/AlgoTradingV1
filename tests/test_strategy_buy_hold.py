from algotrading.broker.types import AccountSnapshot, OrderSide, Position
from algotrading.strategies.base import StrategyContext
from algotrading.strategies.buy_hold import BuyAndHold


def _account(cash: float = 10_000.0) -> AccountSnapshot:
    return AccountSnapshot(
        equity=cash,
        cash=cash,
        buying_power=cash * 2,
        long_market_value=0.0,
        short_market_value=0.0,
        portfolio_value=cash,
    )


def test_buys_unheld_universe_symbols() -> None:
    ctx = StrategyContext(
        account=_account(10_000),
        positions=[],
        market_data=None,  # type: ignore[arg-type]
        universe=["SPY", "QQQ"],
    )
    intents = BuyAndHold().generate_orders(ctx)
    assert {i.symbol for i in intents} == {"SPY", "QQQ"}
    assert all(i.side == OrderSide.BUY for i in intents)
    assert all(i.notional is not None for i in intents)
    total = sum(i.notional for i in intents)
    assert total == 10_000 * 0.95


def test_skips_already_held_symbols() -> None:
    held = Position(
        symbol="SPY",
        qty=10,
        avg_entry_price=400,
        current_price=410,
        market_value=4100,
        unrealized_pnl=100,
        unrealized_pnl_pct=0.025,
    )
    ctx = StrategyContext(
        account=_account(10_000),
        positions=[held],
        market_data=None,  # type: ignore[arg-type]
        universe=["SPY", "QQQ"],
    )
    intents = BuyAndHold().generate_orders(ctx)
    assert [i.symbol for i in intents] == ["QQQ"]


def test_no_orders_when_fully_invested() -> None:
    held = [
        Position(symbol=s, qty=1, avg_entry_price=1, current_price=1,
                 market_value=1, unrealized_pnl=0, unrealized_pnl_pct=0)
        for s in ("SPY", "QQQ")
    ]
    ctx = StrategyContext(
        account=_account(0),
        positions=held,
        market_data=None,  # type: ignore[arg-type]
        universe=["SPY", "QQQ"],
    )
    assert BuyAndHold().generate_orders(ctx) == []
