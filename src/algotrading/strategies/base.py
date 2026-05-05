from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

from algotrading.broker.types import AccountSnapshot, OrderIntent, Position
from algotrading.data import MarketData


@dataclass
class StrategyContext:
    account: AccountSnapshot
    positions: list[Position]
    market_data: MarketData
    universe: list[str]


class Strategy(ABC):
    """Pure decision-maker. Returns OrderIntents; the runner submits them.

    Strategies don't touch the broker directly — that keeps them easy to test
    and lets us replay them against historical data later.
    """

    name: str

    @abstractmethod
    def generate_orders(self, ctx: StrategyContext) -> list[OrderIntent]:
        ...
