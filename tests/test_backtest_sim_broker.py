from datetime import date

import pytest

from algotrading.backtest.broker import SimBroker
from algotrading.broker.types import OrderIntent, OrderSide


def test_buy_with_notional_computes_qty_and_debits_cash():
    broker = SimBroker(initial_cash=10_000)
    intent = OrderIntent(symbol="SPY", side=OrderSide.BUY, notional=1_000)

    trade = broker.submit_order(intent, fill_price=100.0, on_date=date(2024, 1, 2))

    assert trade is not None
    assert trade.qty == 10.0
    assert trade.notional == pytest.approx(1_000)
    assert broker.cash == pytest.approx(9_000)
    positions = broker.get_positions({"SPY": 100.0})
    assert positions[0].symbol == "SPY"
    assert positions[0].qty == 10.0


def test_buy_caps_to_available_cash():
    broker = SimBroker(initial_cash=500)
    intent = OrderIntent(symbol="SPY", side=OrderSide.BUY, notional=1_000)

    trade = broker.submit_order(intent, fill_price=100.0, on_date=date(2024, 1, 2))

    assert trade is not None
    assert trade.qty == pytest.approx(5.0)
    assert broker.cash == pytest.approx(0.0)


def test_sell_realizes_pnl_via_fifo_lots():
    broker = SimBroker(initial_cash=10_000)
    broker.submit_order(
        OrderIntent(symbol="SPY", side=OrderSide.BUY, qty=10),
        fill_price=100.0,
        on_date=date(2024, 1, 2),
    )
    broker.submit_order(
        OrderIntent(symbol="SPY", side=OrderSide.BUY, qty=10),
        fill_price=110.0,
        on_date=date(2024, 1, 3),
    )
    # Sell 15 — consumes the full first lot (10@100) and half the second (5@110).
    trade = broker.submit_order(
        OrderIntent(symbol="SPY", side=OrderSide.SELL, qty=15),
        fill_price=120.0,
        on_date=date(2024, 1, 4),
    )

    assert trade is not None
    expected_pnl = 10 * (120 - 100) + 5 * (120 - 110)  # 200 + 50 = 250
    assert trade.realized_pnl == pytest.approx(expected_pnl)
    # 5 shares left, all from the second lot.
    positions = broker.get_positions({"SPY": 120.0})
    assert positions[0].qty == pytest.approx(5.0)
    assert positions[0].avg_entry_price == pytest.approx(110.0)


def test_sell_without_position_is_no_op():
    broker = SimBroker(initial_cash=10_000)
    trade = broker.submit_order(
        OrderIntent(symbol="SPY", side=OrderSide.SELL, qty=1),
        fill_price=100.0,
        on_date=date(2024, 1, 2),
    )
    assert trade is None
    assert broker.cash == 10_000
    assert broker.trades == []


def test_full_sell_clears_holding():
    broker = SimBroker(initial_cash=10_000)
    broker.submit_order(
        OrderIntent(symbol="SPY", side=OrderSide.BUY, qty=10),
        fill_price=100.0,
        on_date=date(2024, 1, 2),
    )
    broker.submit_order(
        OrderIntent(symbol="SPY", side=OrderSide.SELL, qty=10),
        fill_price=110.0,
        on_date=date(2024, 1, 3),
    )
    assert broker.get_positions({"SPY": 110.0}) == []
    assert broker.cash == pytest.approx(10_000 + 10 * 10)


def test_account_marks_long_value_with_supplied_prices():
    broker = SimBroker(initial_cash=10_000)
    broker.submit_order(
        OrderIntent(symbol="SPY", side=OrderSide.BUY, qty=10),
        fill_price=100.0,
        on_date=date(2024, 1, 2),
    )
    account = broker.get_account({"SPY": 105.0})
    assert account.cash == pytest.approx(9_000)
    assert account.long_market_value == pytest.approx(1_050)
    assert account.equity == pytest.approx(10_050)
