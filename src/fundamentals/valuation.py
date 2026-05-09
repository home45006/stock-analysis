"""估值类因子：PE / PB / PEG。

财务数据按 ``ann_date`` 对齐，确保无未来函数。
"""

from __future__ import annotations

import pandas as pd


def pe_ratio(close: pd.Series, eps_ttm: pd.Series) -> pd.Series:
    """PE = 收盘价 / TTM EPS。eps_ttm 为 0 或 NaN 时返回 NaN。"""
    return close / eps_ttm.where(eps_ttm > 0)


def pb_ratio(close: pd.Series, bps: pd.Series) -> pd.Series:
    """PB = 收盘价 / 每股净资产。"""
    return close / bps.where(bps > 0)


def peg_ratio(pe: pd.Series, growth_pct: pd.Series) -> pd.Series:
    """PEG = PE / (盈利增速 × 100)。增速以小数传入（0.2 表示 20%）。"""
    return pe / (growth_pct * 100).where((growth_pct * 100).abs() > 0)


__all__ = ["pb_ratio", "pe_ratio", "peg_ratio"]
