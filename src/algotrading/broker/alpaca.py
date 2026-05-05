from __future__ import annotations

from datetime import datetime

from alpaca.trading.client import TradingClient
from alpaca.trading.enums import OrderSide as AlpacaOrderSide
from alpaca.trading.enums import TimeInForce as AlpacaTIF
from alpaca.trading.requests import LimitOrderRequest, MarketOrderRequest

from algotrading.broker.types import (
    AccountSnapshot,
    OrderIntent,
    OrderResult,
    OrderSide,
    OrderType,
    Position,
    TimeInForce,
)
from algotrading.logging import get_logger

log = get_logger(__name__)

_SIDE_MAP = {OrderSide.BUY: AlpacaOrderSide.BUY, OrderSide.SELL: AlpacaOrderSide.SELL}
_TIF_MAP = {TimeInForce.DAY: AlpacaTIF.DAY, TimeInForce.GTC: AlpacaTIF.GTC}


class AlpacaBroker:
    """Thin adapter over alpaca-py's TradingClient.

    Keeps Alpaca-specific types out of the rest of the codebase so we can swap
    brokers later without touching strategies or the runner.
    """

    def __init__(self, api_key: str, secret_key: str, paper: bool = True) -> None:
        self._client = TradingClient(api_key, secret_key, paper=paper)
        self.paper = paper

    def get_account(self) -> AccountSnapshot:
        a = self._client.get_account()
        return AccountSnapshot(
            equity=float(a.equity),
            cash=float(a.cash),
            buying_power=float(a.buying_power),
            long_market_value=float(a.long_market_value or 0),
            short_market_value=float(a.short_market_value or 0),
            portfolio_value=float(a.portfolio_value),
        )

    def get_positions(self) -> list[Position]:
        return [
            Position(
                symbol=p.symbol,
                qty=float(p.qty),
                avg_entry_price=float(p.avg_entry_price),
                current_price=float(p.current_price or 0),
                market_value=float(p.market_value or 0),
                unrealized_pnl=float(p.unrealized_pl or 0),
                unrealized_pnl_pct=float(p.unrealized_plpc or 0),
            )
            for p in self._client.get_all_positions()
        ]

    def submit_order(self, intent: OrderIntent) -> OrderResult:
        side = _SIDE_MAP[intent.side]
        tif = _TIF_MAP[intent.time_in_force]

        kwargs = dict(
            symbol=intent.symbol,
            side=side,
            time_in_force=tif,
            client_order_id=intent.client_order_id,
        )
        if intent.qty is not None:
            kwargs["qty"] = intent.qty
        else:
            kwargs["notional"] = intent.notional

        if intent.order_type == OrderType.MARKET:
            request = MarketOrderRequest(**kwargs)
        else:
            request = LimitOrderRequest(limit_price=intent.limit_price, **kwargs)

        log.info(
            "broker.submit_order",
            symbol=intent.symbol,
            side=intent.side.value,
            qty=intent.qty,
            notional=intent.notional,
            type=intent.order_type.value,
        )
        order = self._client.submit_order(order_data=request)

        return OrderResult(
            broker_order_id=str(order.id),
            client_order_id=order.client_order_id,
            symbol=order.symbol,
            side=intent.side,
            qty=float(order.qty) if order.qty else None,
            filled_qty=float(order.filled_qty or 0),
            filled_avg_price=(
                float(order.filled_avg_price) if order.filled_avg_price else None
            ),
            status=str(order.status),
            submitted_at=order.submitted_at or datetime.utcnow(),
            filled_at=order.filled_at,
        )

    def is_market_open(self) -> bool:
        return self._client.get_clock().is_open
