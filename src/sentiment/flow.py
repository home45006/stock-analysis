"""资金流类因子：北向资金、主力净流入。"""

from __future__ import annotations

import pandas as pd


def north_money_chg(hold_market_value: pd.Series, n: int = 5) -> pd.Series:
    """北向资金近 n 日持仓市值变化。"""
    return hold_market_value - hold_market_value.shift(n)


def north_money_chg_pct(hold_market_value: pd.Series, n: int = 5) -> pd.Series:
    """北向资金近 n 日持仓变化的百分比。"""
    prev = hold_market_value.shift(n)
    return (hold_market_value - prev) / prev.where(prev > 0)


def fillna_with_default(series: pd.Series, default: float = 0.0) -> pd.Series:
    """缺失值填默认值，方便下游策略。"""
    return series.fillna(default)


__all__ = ["fillna_with_default", "north_money_chg", "north_money_chg_pct"]
