from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from algotrading.broker.types import (
    AccountSnapshot,
    OrderIntent,
    OrderSide,
    Position,
)


@dataclass
class _Lot:
    qty: float
    price: float


@dataclass
class _Holding:
    """Open position tracked as a FIFO queue of buy lots."""

    symbol: str
    qty: float = 0.0
    cost_basis: float = 0.0
    lots: list[_Lot] = field(default_factory=list)

    @property
    def avg_entry_price(self) -> float:
        return self.cost_basis / self.qty if self.qty else 0.0


@dataclass(frozen=True)
class SimTrade:
    """A single fill in the simulator. Conceptually mirrors `OrderResult`."""

    date: date
    symbol: str
    side: OrderSide
    qty: float
    price: float
    notional: float
    realized_pnl: float = 0.0


class SimBroker:
    """In-memory paper broker for backtests.

    - Fills orders synchronously at a caller-supplied price.
    - Supports either `qty` or `notional` intents (notional → qty = notional / price).
    - Tracks position cost basis with FIFO buy lots so we can compute realized
      P&L on sells (used downstream for win-rate stats).
    - Disallows shorting and over-spending — silently skipping the fill keeps
      the engine simple and matches the "naive" framing in the design doc.
    """

    def __init__(self, initial_cash: float) -> None:
        if initial_cash <= 0:
            raise ValueError("initial_cash must be positive")
        self.initial_cash = float(initial_cash)
        self.cash = float(initial_cash)
        self._holdings: dict[str, _Holding] = {}
        self.trades: list[SimTrade] = []

    def submit_order(
        self,
        intent: OrderIntent,
        *,
        fill_price: float,
        on_date: date,
    ) -> SimTrade | None:
        if fill_price <= 0:
            return None

        if intent.qty is not None:
            qty = float(intent.qty)
        else:
            assert intent.notional is not None  # OrderIntent invariant
            qty = float(intent.notional) / fill_price

        if qty <= 0:
            return None

        if intent.side == OrderSide.BUY:
            cost = qty * fill_price
            if cost > self.cash + 1e-9:
                # Cap at available cash rather than over-leveraging.
                qty = self.cash / fill_price
                cost = qty * fill_price
                if qty <= 0:
                    return None
            self.cash -= cost
            holding = self._holdings.setdefault(intent.symbol, _Holding(intent.symbol))
            holding.qty += qty
            holding.cost_basis += cost
            holding.lots.append(_Lot(qty=qty, price=fill_price))
            trade = SimTrade(
                date=on_date,
                symbol=intent.symbol,
                side=OrderSide.BUY,
                qty=qty,
                price=fill_price,
                notional=cost,
                realized_pnl=0.0,
            )
        else:  # SELL
            holding = self._holdings.get(intent.symbol)
            if holding is None or holding.qty <= 0:
                return None
            qty = min(qty, holding.qty)
            proceeds = qty * fill_price
            realized = self._consume_lots(holding, qty, fill_price)
            self.cash += proceeds
            if holding.qty <= 1e-9:
                self._holdings.pop(intent.symbol, None)
            trade = SimTrade(
                date=on_date,
                symbol=intent.symbol,
                side=OrderSide.SELL,
                qty=qty,
                price=fill_price,
                notional=proceeds,
                realized_pnl=realized,
            )

        self.trades.append(trade)
        return trade

    @staticmethod
    def _consume_lots(holding: _Holding, qty: float, sell_price: float) -> float:
        """FIFO-consume `qty` shares from `holding.lots`, returning realized P&L."""
        remaining = qty
        realized = 0.0
        consumed_basis = 0.0
        while remaining > 1e-12 and holding.lots:
            lot = holding.lots[0]
            take = min(lot.qty, remaining)
            realized += take * (sell_price - lot.price)
            consumed_basis += take * lot.price
            lot.qty -= take
            remaining -= take
            if lot.qty <= 1e-12:
                holding.lots.pop(0)
        holding.qty -= qty
        holding.cost_basis -= consumed_basis
        if holding.qty <= 1e-9:
            holding.qty = 0.0
            holding.cost_basis = 0.0
            holding.lots.clear()
        return realized

    def get_account(self, mark_prices: dict[str, float]) -> AccountSnapshot:
        long_value = sum(
            h.qty * mark_prices.get(sym, h.avg_entry_price)
            for sym, h in self._holdings.items()
        )
        equity = self.cash + long_value
        return AccountSnapshot(
            equity=equity,
            cash=self.cash,
            buying_power=self.cash,
            long_market_value=long_value,
            short_market_value=0.0,
            portfolio_value=equity,
        )

    def get_positions(self, mark_prices: dict[str, float]) -> list[Position]:
        out: list[Position] = []
        for symbol, h in self._holdings.items():
            price = mark_prices.get(symbol, h.avg_entry_price)
            market_value = h.qty * price
            unrealized = market_value - h.cost_basis
            unrealized_pct = (unrealized / h.cost_basis) if h.cost_basis else 0.0
            out.append(
                Position(
                    symbol=symbol,
                    qty=h.qty,
                    avg_entry_price=h.avg_entry_price,
                    current_price=price,
                    market_value=market_value,
                    unrealized_pnl=unrealized,
                    unrealized_pnl_pct=unrealized_pct,
                )
            )
        return out
