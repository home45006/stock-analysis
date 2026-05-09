"""每日 Top-N 关注列表生成。

整合：
- 调度多个策略产出 SignalSet
- aggregator 聚合
- risk filters 过滤
- ranker 行业分散

输出：DailyWatchlist + signals 表落盘
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

import pandas as pd
from loguru import logger

from src.data.schemas import SIGNALS
from src.data.storage import write_partitioned
from src.risk.filters import FilterResult, filter_candidates
from src.screener.aggregator import AggregatedSignal, aggregate
from src.screener.ranker import rank_with_industry_diversity
from src.settings import get_settings
from src.strategies.base import SignalSet


@dataclass
class DailyWatchlist:
    """单日关注列表。"""

    as_of: date
    items: list[AggregatedSignal]
    explanations: dict[str, str] = field(default_factory=dict)
    filter_results: list[FilterResult] = field(default_factory=list)

    def to_dataframe(self) -> pd.DataFrame:
        rows = []
        for item in self.items:
            rows.append(
                {
                    "code": item.code,
                    "score": item.score,
                    "voted_by": ",".join(item.voted_by),
                    "explanation": self.explanations.get(item.code, ""),
                }
            )
        return pd.DataFrame(rows)


def build_watchlist(
    *,
    signal_sets: list[SignalSet],
    as_of: date,
    basic: pd.DataFrame,
    industry_map: dict[str, str] | None = None,
    weights: dict[str, float] | None = None,
    top_n: int = 20,
    industry_max_picks: int = 5,
    min_strategies_voted: int = 1,
    liquidity: pd.Series | None = None,
    explainers: dict[str, Any] | None = None,
) -> DailyWatchlist:
    """端到端：聚合 → 过滤 → 排序 → 解释 → 持久化。

    Args:
        signal_sets: 各策略输出
        as_of: 截面日期
        basic: stock_basic
        industry_map: ``{code -> industry_l1}``；None 则按 basic 推断
        weights: 策略权重
        top_n / industry_max_picks: 排序参数
        min_strategies_voted: 聚合最少投票数
        liquidity: 流动性数据
        explainers: ``{strategy_name: Strategy实例}``，用于生成解释
    """
    aggregated = aggregate(
        signal_sets, weights=weights, min_strategies_voted=min_strategies_voted
    )
    if not aggregated:
        return DailyWatchlist(as_of=as_of, items=[])

    filtered, filter_results = filter_candidates(
        aggregated,
        as_of=as_of,
        basic=basic,
        liquidity=liquidity,
    )

    if industry_map is None:
        industry_map = _infer_industry_map(basic)

    ranked = rank_with_industry_diversity(
        filtered,
        industry_map=industry_map,
        top_n=top_n,
        industry_max_picks=industry_max_picks,
    )

    explanations = _generate_explanations(ranked, signal_sets, explainers)

    return DailyWatchlist(
        as_of=as_of,
        items=ranked,
        explanations=explanations,
        filter_results=filter_results,
    )


def _infer_industry_map(basic: pd.DataFrame) -> dict[str, str]:
    if "code" not in basic.columns or "industry_l1" not in basic.columns:
        return {}
    return {
        str(r["code"]): str(r.get("industry_l1") or "unknown") for _, r in basic.iterrows()
    }


def _generate_explanations(
    items: list[AggregatedSignal],
    signal_sets: list[SignalSet],
    explainers: dict[str, Any] | None,
) -> dict[str, str]:
    """为每只入选股票生成"人话"解释。

    若提供 ``explainers={strategy_name: Strategy}``，调用其 ``describe(signal)``；
    否则用通用模板。
    """
    if explainers is None:
        explainers = {}

    # 把 SignalSet 重新索引：(strategy, code) -> Signal
    sig_idx: dict[tuple[str, str], Any] = {}
    for sset in signal_sets:
        for s in sset.signals:
            sig_idx[(sset.strategy_name, s.code)] = s

    out: dict[str, str] = {}
    for item in items:
        parts = []
        for strategy_name in item.voted_by:
            sig = sig_idx.get((strategy_name, item.code))
            if sig is None:
                continue
            ex = explainers.get(strategy_name)
            if ex is not None:
                try:
                    parts.append(ex.describe(sig))
                    continue
                except Exception as exc:  # noqa: BLE001
                    logger.warning("describe failed for {} on {}: {}", strategy_name, item.code, exc)
            parts.append(f"[{strategy_name}] score={sig.score:.1f}")
        out[item.code] = " | ".join(parts) if parts else ""
    return out


# ---------------------------------------------------------------------------
# 持久化
# ---------------------------------------------------------------------------


def persist_signals(
    watchlist: DailyWatchlist,
    *,
    strategy_label: str = "ensemble",
) -> int:
    """把关注列表写入 ``data/processed/signals/`` 分区表。"""
    if not watchlist.items:
        return 0
    rows = []
    for item in watchlist.items:
        rows.append(
            {
                "date": watchlist.as_of,
                "code": item.code,
                "strategy": strategy_label,
                "action": "buy",
                "score": float(item.score),
                "reason": watchlist.explanations.get(item.code, ""),
            }
        )
    df = pd.DataFrame(rows)
    settings = get_settings()
    root = settings.data.processed / "signals"
    return write_partitioned(df, SIGNALS, root)


def render_markdown(watchlist: DailyWatchlist) -> str:
    """把当日 watchlist 渲染为简单 Markdown。"""
    lines = [
        f"# 每日关注列表 - {watchlist.as_of}",
        "",
        f"共 {len(watchlist.items)} 只入选。",
        "",
        "| 排名 | 代码 | 加权分数 | 投票策略 | 理由 |",
        "|---|---|---|---|---|",
    ]
    for i, item in enumerate(watchlist.items, start=1):
        lines.append(
            f"| {i} | {item.code} | {item.score:.1f} | "
            f"{','.join(item.voted_by)} | {watchlist.explanations.get(item.code, '')} |"
        )
    return "\n".join(lines)


def write_markdown(watchlist: DailyWatchlist, dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(render_markdown(watchlist), encoding="utf-8")
    return dest


__all__ = [
    "DailyWatchlist",
    "build_watchlist",
    "persist_signals",
    "render_markdown",
    "write_markdown",
]
