"""策略库 + 自动发现机制。"""

from __future__ import annotations

import importlib
import pkgutil
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from src.strategies.base import Strategy

from src.strategies.base import Action, Signal, SignalSet


def discover_strategies() -> dict[str, type[Strategy]]:
    """扫描 strategies 包，发现所有 Strategy 子类。"""
    from src.strategies.base import Strategy as _Strategy

    out: dict[str, type[_Strategy]] = {}
    for _, modname, _ in pkgutil.iter_modules(__path__):
        if modname in {"base", "__init__"}:
            continue
        mod = importlib.import_module(f"src.strategies.{modname}")
        for attr_name in dir(mod):
            obj = getattr(mod, attr_name)
            if (
                isinstance(obj, type)
                and issubclass(obj, _Strategy)
                and obj is not _Strategy
                and bool(getattr(obj, "name", ""))
            ):
                out[obj.name] = obj
    return out


def get_strategy(name: str) -> type[Strategy]:
    """按 name 取一个策略类。"""
    registry = discover_strategies()
    if name not in registry:
        raise KeyError(f"strategy '{name}' not found; known: {list(registry)}")
    return registry[name]


__all__ = ["Action", "Signal", "SignalSet", "discover_strategies", "get_strategy"]
