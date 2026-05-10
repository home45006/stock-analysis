"""元数据类因子：行业、市值、上市天数。"""

from __future__ import annotations

from datetime import date

import pandas as pd


def days_listed(list_date: pd.Series, as_of: date) -> pd.Series:
    """上市天数。``list_date`` 必须是 datelike。"""
    asof_ts = pd.Timestamp(as_of)
    listed = pd.to_datetime(list_date, errors="coerce")
    return (asof_ts - listed).dt.days


def market_cap(total_share: pd.Series, close: pd.Series) -> pd.Series:
    """总市值（元）= 总股本 × 当日收盘。"""
    return total_share * close


def industry_group(industry: pd.Series) -> pd.Series:
    """规范化行业字段（NaN -> 'unknown'）。"""
    return industry.fillna("unknown").astype(str)


__all__ = ["days_listed", "industry_group", "market_cap"]
