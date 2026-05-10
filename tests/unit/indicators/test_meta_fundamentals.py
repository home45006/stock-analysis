"""单元测试：meta + fundamentals 因子。"""

from __future__ import annotations

from datetime import date

import pandas as pd
import pytest

from src.fundamentals import growth, profitability, quality, valuation
from src.indicators import meta


def test_days_listed() -> None:
    listed = pd.Series([date(2020, 1, 1), date(2024, 6, 30)])
    days = meta.days_listed(listed, as_of=date(2025, 1, 1))
    # 2020-01-01 距 2025-01-01 = 1827 天
    assert int(days.iloc[0]) == 1827
    assert int(days.iloc[1]) == 185


def test_market_cap() -> None:
    total = pd.Series([1_000_000, 2_000_000])
    close = pd.Series([10.0, 20.0])
    mc = meta.market_cap(total, close)
    assert mc.iloc[0] == 10_000_000
    assert mc.iloc[1] == 40_000_000


def test_pe_ratio() -> None:
    close = pd.Series([100.0, 50.0])
    eps = pd.Series([10.0, 0.0])  # 第二个 eps=0 -> NaN
    pe = valuation.pe_ratio(close, eps)
    assert pe.iloc[0] == pytest.approx(10.0)
    assert pd.isna(pe.iloc[1])


def test_pb_ratio() -> None:
    close = pd.Series([100.0])
    bps = pd.Series([20.0])
    pb = valuation.pb_ratio(close, bps)
    assert pb.iloc[0] == pytest.approx(5.0)


def test_roe_ttm() -> None:
    np = pd.Series([100.0])
    eq = pd.Series([1000.0])
    roe = profitability.roe_ttm(np, eq)
    assert roe.iloc[0] == pytest.approx(0.1)


def test_yoy_growth_quarterly() -> None:
    # 8 个季度，第 5 季度 = 第 1 季度 * 1.2
    s = pd.Series([100.0, 110, 120, 130, 120, 132, 144, 156], dtype="float64")
    g = growth.yoy_growth(s, periods_per_year=4)
    assert g.iloc[4] == pytest.approx(0.2)


def test_cash_flow_to_profit() -> None:
    cf = pd.Series([100.0])
    np = pd.Series([50.0])
    q = quality.cash_flow_to_profit(cf, np)
    assert q.iloc[0] == pytest.approx(2.0)


def test_industry_group_fillna() -> None:
    s = pd.Series(["银行", None, "食品"])
    out = meta.industry_group(s)
    assert out.iloc[1] == "unknown"
