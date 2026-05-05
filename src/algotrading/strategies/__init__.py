from algotrading.strategies.base import Strategy, StrategyContext
from algotrading.strategies.buy_hold import BuyAndHold

REGISTRY: dict[str, type[Strategy]] = {
    "buy_hold": BuyAndHold,
}


def get_strategy(name: str) -> type[Strategy]:
    if name not in REGISTRY:
        raise KeyError(f"Unknown strategy '{name}'. Available: {sorted(REGISTRY)}")
    return REGISTRY[name]


__all__ = ["Strategy", "StrategyContext", "BuyAndHold", "REGISTRY", "get_strategy"]
