"""单元测试：technical indicators - 与人工计算的金标准对照。"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from src.indicators import technical as t


@pytest.fixture
def closes() -> pd.Series:
    return pd.Series(
        [10, 11, 12, 11, 13, 14, 15, 14, 16, 17, 18, 19, 20, 19, 21],
        dtype="float64",
    )


def test_ma_simple(closes: pd.Series) -> None:
    ma3 = t.ma(closes, 3)
    # 第 3 个值 = (10+11+12)/3 = 11.0
    assert ma3.iloc[2] == pytest.approx(11.0)
    # 前两个 NaN
    assert pd.isna(ma3.iloc[0])
    assert pd.isna(ma3.iloc[1])


def test_ema_recursion(closes: pd.Series) -> None:
    ema3 = t.ema(closes, 3)
    # alpha = 2/(3+1) = 0.5；前两个 NaN（min_periods=3）
    assert pd.isna(ema3.iloc[0])
    assert pd.isna(ema3.iloc[1])
    # 第 3 个值 = first valid SMA seed: pandas ewm with min_periods=3 starts emitting at index 2
    assert ema3.iloc[2] == pytest.approx(11.25)


def test_macd_three_columns(closes: pd.Series) -> None:
    s = pd.Series(np.arange(100, dtype="float64"))
    out = t.macd(s)
    assert set(out.columns) == {"dif", "dea", "hist"}
    # 单调递增序列：DIF 应该是正的稳定值
    assert out["dif"].iloc[-1] > 0


def test_rsi_bounded_0_100() -> None:
    np.random.seed(0)
    s = pd.Series(100 + np.cumsum(np.random.normal(0, 1, 200)))
    rsi = t.rsi(s, 14)
    # RSI 应该在 [0, 100] 范围
    valid = rsi.dropna()
    assert valid.min() >= 0
    assert valid.max() <= 100


def test_rsi_all_gains_returns_100() -> None:
    """全涨：avg_loss=0，RSI 应当返回 100。"""
    s = pd.Series(np.arange(1, 50, dtype="float64"))
    rsi = t.rsi(s, 14)
    assert rsi.dropna().iloc[-1] == pytest.approx(100.0)


def test_bollinger_bands_around_mid() -> None:
    s = pd.Series(np.full(50, 100.0))  # 常数序列
    out = t.bollinger(s, 20)
    valid = out.dropna()
    assert (valid["mid"] == 100.0).all()
    # 常数序列 std=0 -> upper == lower == mid
    assert (valid["upper"] == valid["mid"]).all()


def test_kdj_bounded() -> None:
    np.random.seed(0)
    h = pd.Series(105 + np.cumsum(np.random.normal(0, 1, 100)))
    low = h - 1
    close = h - 0.5
    out = t.kdj(h, low, close)
    # K, D 在 [0, 100] 范围
    valid_k = out["k"].dropna()
    assert valid_k.min() >= 0 and valid_k.max() <= 100


def test_atr_positive() -> None:
    h = pd.Series([10.0, 11.0, 12.0, 13.0, 14.0, 15.0, 16.0, 17.0])
    low = pd.Series([9.0, 10.0, 11.0, 12.0, 13.0, 14.0, 15.0, 16.0])
    close = pd.Series([9.5, 10.5, 11.5, 12.5, 13.5, 14.5, 15.5, 16.5])
    atr = t.atr(h, low, close, 3)
    assert atr.dropna().iloc[0] > 0


def test_volume_ratio() -> None:
    v = pd.Series([100, 100, 100, 100, 100, 200])
    vr = t.volume_ratio(v, n=5)
    # 第 6 天的量比 = 200 / mean([100,100,100,100,100]) = 2.0
    assert vr.iloc[-1] == pytest.approx(2.0)


def test_n_day_high() -> None:
    s = pd.Series([5, 6, 7, 8, 9, 10, 9, 11])
    nh = t.n_day_high(s, n=5)
    # 第 8 个值（11）相比前 4 个 max=9，应当为 1
    assert nh.iloc[-1] == 1
    # 第 7 个值（9）不超过前 4 个 max=8，应当为 0
    assert nh.iloc[-2] == 0
