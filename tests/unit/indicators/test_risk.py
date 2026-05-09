"""单元测试：风控因子。"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from src.indicators import risk as r


def test_realized_vol_positive() -> None:
    np.random.seed(0)
    close = pd.Series(100 * np.exp(np.cumsum(np.random.normal(0, 0.01, 100))))
    vol = r.realized_vol(close, 20)
    valid = vol.dropna()
    assert (valid > 0).all()
    # 标的波动率约 16% 年化，允许 ±0.05 容差
    assert 0.10 < valid.mean() < 0.25


def test_realized_vol_constant_zero() -> None:
    close = pd.Series(np.full(50, 100.0))
    vol = r.realized_vol(close, 20)
    # 常数序列 -> 收益为 0 -> std=0
    assert vol.dropna().iloc[-1] == pytest.approx(0.0, abs=1e-9)


def test_avg_amount() -> None:
    a = pd.Series([100, 200, 300, 400, 500])
    avg = r.avg_amount(a, n=3)
    # 第 5 个值 = mean([300,400,500]) = 400
    assert avg.iloc[-1] == pytest.approx(400.0)


def test_max_drawdown_negative() -> None:
    close = pd.Series([100, 105, 110, 95, 100, 90, 95])
    dd = r.max_drawdown(close, n=5)
    # 应当是负值（回撤）
    assert dd.dropna().iloc[-1] <= 0


def test_max_drawdown_no_drawdown_when_monotonic() -> None:
    close = pd.Series(np.arange(1, 50, dtype="float64"))
    dd = r.max_drawdown(close, n=10)
    # 单调递增 -> 历史最大值就是当前值，回撤 = 0
    assert dd.dropna().iloc[-1] == pytest.approx(0.0)
