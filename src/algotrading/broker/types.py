from dataclasses import dataclass
from datetime import datetime
from enum import Enum


class OrderSide(str, Enum):
    BUY = "buy"
    SELL = "sell"


class OrderType(str, Enum):
    MARKET = "market"
    LIMIT = "limit"


class TimeInForce(str, Enum):
    DAY = "day"
    GTC = "gtc"


@dataclass(frozen=True)
class OrderIntent:
    """A strategy's request to trade. Either qty or notional must be set, not both."""

    symbol: str
    side: OrderSide
    qty: float | None = None
    notional: float | None = None
    order_type: OrderType = OrderType.MARKET
    limit_price: float | None = None
    time_in_force: TimeInForce = TimeInForce.DAY
    client_order_id: str | None = None

    def __post_init__(self) -> None:
        if (self.qty is None) == (self.notional is None):
            raise ValueError("Exactly one of qty or notional must be set")
        if self.order_type == OrderType.LIMIT and self.limit_price is None:
            raise ValueError("limit_price required for LIMIT orders")


@dataclass(frozen=True)
class OrderResult:
    """The broker's response to a submitted order."""

    broker_order_id: str
    client_order_id: str | None
    symbol: str
    side: OrderSide
    qty: float | None
    filled_qty: float
    filled_avg_price: float | None
    status: str
    submitted_at: datetime
    filled_at: datetime | None


@dataclass(frozen=True)
class Position:
    symbol: str
    qty: float
    avg_entry_price: float
    current_price: float
    market_value: float
    unrealized_pnl: float
    unrealized_pnl_pct: float


@dataclass(frozen=True)
class AccountSnapshot:
    equity: float
    cash: float
    buying_power: float
    long_market_value: float
    short_market_value: float
    portfolio_value: float
