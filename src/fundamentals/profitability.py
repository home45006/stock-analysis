"""盈利能力类：ROE-TTM / ROA / 毛利率。"""

from __future__ import annotations

import pandas as pd


def roe_ttm(net_profit_ttm: pd.Series, equity_avg: pd.Series) -> pd.Series:
    """ROE = 归母净利润(TTM) / 平均净资产。"""
    return net_profit_ttm / equity_avg.where(equity_avg > 0)


def roa(net_profit_ttm: pd.Series, total_assets_avg: pd.Series) -> pd.Series:
    return net_profit_ttm / total_assets_avg.where(total_assets_avg > 0)


def gross_margin(revenue: pd.Series, cogs: pd.Series) -> pd.Series:
    """毛利率 = (营收 - 营业成本) / 营收。"""
    return (revenue - cogs) / revenue.where(revenue > 0)


__all__ = ["gross_margin", "roa", "roe_ttm"]
