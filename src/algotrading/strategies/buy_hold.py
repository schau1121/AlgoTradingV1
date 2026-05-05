from __future__ import annotations

from algotrading.broker.types import OrderIntent, OrderSide
from algotrading.strategies.base import Strategy, StrategyContext


class BuyAndHold(Strategy):
    """Equal-weight buy-and-hold across the universe.

    On each run: if a symbol from the universe is not held, buy a notional
    slice equal to (cash / number_of_unheld_symbols). Never sells. Useful as
    end-to-end pipeline smoke test, not as alpha.
    """

    name = "buy_hold"

    def __init__(self, allocation_fraction: float = 0.95) -> None:
        self.allocation_fraction = allocation_fraction

    def generate_orders(self, ctx: StrategyContext) -> list[OrderIntent]:
        held = {p.symbol for p in ctx.positions}
        to_buy = [s for s in ctx.universe if s not in held]
        if not to_buy:
            return []

        budget = ctx.account.cash * self.allocation_fraction
        per_symbol = budget / len(to_buy)
        if per_symbol < 1.0:
            return []

        return [
            OrderIntent(symbol=symbol, side=OrderSide.BUY, notional=round(per_symbol, 2))
            for symbol in to_buy
        ]
