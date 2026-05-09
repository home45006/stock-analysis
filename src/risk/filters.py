"""风控硬性过滤。

输入：聚合后的候选 + 数据上下文；输出：通过过滤的子集。

过滤项：
- ST / 退市
- 停牌
- 新上市不足 N 天
- 流动性（近 20 日均成交额低于阈值）
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import TYPE_CHECKING

import pandas as pd

if TYPE_CHECKING:
    from src.screener.aggregator import AggregatedSignal


@dataclass(frozen=True)
class FilterResult:
    """单只股票的过滤结果。"""

    code: str
    passed: bool
    reasons: list[str]


def filter_candidates(
    candidates: list[AggregatedSignal],
    *,
    as_of: date,
    basic: pd.DataFrame,
    liquidity: pd.Series | None = None,
    min_days_listed: int = 60,
    min_liquidity: float = 5e7,
    exclude_st: bool = True,
) -> tuple[list[AggregatedSignal], list[FilterResult]]:
    """对候选列表跑全部硬过滤。

    Args:
        candidates: 聚合后的候选
        as_of: 截面日期
        basic: stock_basic 表（需含 code/status/list_date/name）
        liquidity: 每只股票的近 N 日均成交额（``code -> amount``）
        min_days_listed: 最少上市天数
        min_liquidity: 最低近 N 日均成交额
        exclude_st: 是否剔除 ST

    Returns:
        ``(passed, all_results)`` —— passed 只含通过的；all_results 含全部含原因。
    """
    # 准备 basic 索引
    basic = basic.set_index("code") if "code" in basic.columns else basic.copy()

    passed: list[AggregatedSignal] = []
    results: list[FilterResult] = []
    for cand in candidates:
        reasons: list[str] = []
        info = basic.loc[cand.code] if cand.code in basic.index else None
        if info is None:
            reasons.append("missing_basic_info")
        else:
            status = str(info.get("status", "normal"))
            if status in {"delisted", "suspended"}:
                reasons.append(f"status_{status}")
            name = str(info.get("name", "") or "")
            if exclude_st and ("ST" in name.upper()):
                reasons.append("st")
            list_date = info.get("list_date")
            if pd.notna(list_date):
                ld = pd.to_datetime(list_date).date()
                if (as_of - ld).days < min_days_listed:
                    reasons.append("new_listing")
        if liquidity is not None and cand.code in liquidity.index:
            amt = float(liquidity.loc[cand.code])
            if amt < min_liquidity:
                reasons.append(f"low_liquidity_{int(amt)}")
        ok = not reasons
        results.append(FilterResult(code=cand.code, passed=ok, reasons=reasons))
        if ok:
            passed.append(cand)
    return passed, results


__all__ = ["FilterResult", "filter_candidates"]
