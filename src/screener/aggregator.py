"""多策略信号聚合：把 N 个策略的 SignalSet 合并成一个候选清单。

聚合规则（v0.1）：
- 同一只股票被多个策略命中 → 加权求和分数
- 多策略冲突（同股一个 buy 一个 sell）→ 优先级：先按 sell（保守），否则按加权 buy
- 至少需要 ``min_strategies_voted`` 个策略看好才入选
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from src.strategies.base import Signal, SignalSet


@dataclass(frozen=True)
class AggregatedSignal:
    """聚合后的单只股票信号。"""

    code: str
    score: float  # 加权汇总
    voted_by: list[str]  # 看好它的策略名列表
    actions: dict[str, str]  # 各策略的 action
    reasons: dict[str, dict[str, Any]]  # 各策略的 reason


def aggregate(
    signal_sets: list[SignalSet],
    *,
    weights: dict[str, float] | None = None,
    min_strategies_voted: int = 1,
) -> list[AggregatedSignal]:
    """聚合多个策略的 SignalSet。

    Args:
        signal_sets: 每个策略一个 SignalSet
        weights: 每个策略的权重 ``{strategy_name: weight}``。未列出的视为 0。
        min_strategies_voted: 至少几个策略看好才入选

    Returns:
        AggregatedSignal 列表，按加权分数降序。
    """
    weights = weights or {s.strategy_name: 1.0 for s in signal_sets}

    # 整理：code -> {strategy_name: Signal}
    by_code: dict[str, dict[str, Signal]] = {}
    for sset in signal_sets:
        for sig in sset.signals:
            by_code.setdefault(sig.code, {})[sset.strategy_name] = sig

    out: list[AggregatedSignal] = []
    for code, by_strategy in by_code.items():
        # 任一策略 sell -> 这只股票出局（保守原则）
        if any(s.action == "sell" for s in by_strategy.values()):
            continue
        buyers = {n: s for n, s in by_strategy.items() if s.action == "buy"}
        if len(buyers) < min_strategies_voted:
            continue
        weighted_score = 0.0
        total_weight = 0.0
        for name, sig in buyers.items():
            w = float(weights.get(name, 0.0))
            weighted_score += w * sig.score
            total_weight += w
        if total_weight <= 0:
            continue
        out.append(
            AggregatedSignal(
                code=code,
                score=weighted_score / total_weight,
                voted_by=sorted(buyers.keys()),
                actions={n: s.action for n, s in by_strategy.items()},
                reasons={n: dict(s.reason) for n, s in by_strategy.items()},
            )
        )
    out.sort(key=lambda x: x.score, reverse=True)
    return out


__all__ = ["AggregatedSignal", "aggregate"]
