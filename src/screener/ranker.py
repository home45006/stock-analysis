"""排序 + 行业分散：取前 N 关注；同行业不超过 K 只。"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from src.screener.aggregator import AggregatedSignal


def rank_with_industry_diversity(
    candidates: list[AggregatedSignal],
    *,
    industry_map: dict[str, str],
    top_n: int = 20,
    industry_max_picks: int = 5,
) -> list[AggregatedSignal]:
    """按 score 降序，应用行业上限。

    Args:
        candidates: 已通过过滤的候选（应当按 score 降序）
        industry_map: ``{code: industry}``，缺失视为 ``"unknown"``
        top_n: 输出前 N
        industry_max_picks: 单行业最多保留多少只
    """
    sorted_cands = sorted(candidates, key=lambda c: c.score, reverse=True)
    out: list[AggregatedSignal] = []
    industry_counter: dict[str, int] = {}
    for cand in sorted_cands:
        ind = industry_map.get(cand.code, "unknown")
        if industry_counter.get(ind, 0) >= industry_max_picks:
            continue
        out.append(cand)
        industry_counter[ind] = industry_counter.get(ind, 0) + 1
        if len(out) >= top_n:
            break
    return out


__all__ = ["rank_with_industry_diversity"]
