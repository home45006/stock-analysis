"""成长类：营收增速、利润增速。"""

from __future__ import annotations

import pandas as pd


def yoy_growth(series: pd.Series, periods_per_year: int = 4) -> pd.Series:
    """同比增速：当前期 / 上一年同期 - 1。

    输入按报告期排序的 series。``periods_per_year`` 默认 4（季报）。
    """
    prev = series.shift(periods_per_year)
    return (series - prev) / prev.abs().where(prev.abs() > 0)


def qoq_growth(series: pd.Series) -> pd.Series:
    """环比增速：当前期 / 上一期 - 1。"""
    prev = series.shift(1)
    return (series - prev) / prev.abs().where(prev.abs() > 0)


__all__ = ["qoq_growth", "yoy_growth"]
