"""技术指标。

所有函数对单只股票（按时间索引）计算；多股票通过 groupby 在
``orchestrator`` 里调度。

实现以纯 numpy/pandas 为主，避免依赖 ta-lib（C 扩展安装不稳定）。
"""

from __future__ import annotations

import numpy as np
import pandas as pd

# ---------------------------------------------------------------------------
# 趋势 / 均线
# ---------------------------------------------------------------------------


def ma(close: pd.Series, n: int) -> pd.Series:
    """简单移动平均。窗口不足返回 NaN。"""
    return close.rolling(window=n, min_periods=n).mean()


def ema(close: pd.Series, n: int) -> pd.Series:
    """指数加权移动平均（α = 2/(n+1)）。"""
    return close.ewm(span=n, adjust=False, min_periods=n).mean()


def macd(
    close: pd.Series, *, fast: int = 12, slow: int = 26, signal: int = 9
) -> pd.DataFrame:
    """MACD：返回 DIF / DEA / HIST 三列。"""
    dif = ema(close, fast) - ema(close, slow)
    dea = dif.ewm(span=signal, adjust=False, min_periods=signal).mean()
    hist = (dif - dea) * 2
    return pd.DataFrame({"dif": dif, "dea": dea, "hist": hist})


# ---------------------------------------------------------------------------
# 振荡指标
# ---------------------------------------------------------------------------


def rsi(close: pd.Series, n: int = 14) -> pd.Series:
    """相对强弱指数（Wilder 平滑）。"""
    delta = close.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.ewm(alpha=1.0 / n, adjust=False, min_periods=n).mean()
    avg_loss = loss.ewm(alpha=1.0 / n, adjust=False, min_periods=n).mean()
    rs = avg_gain / avg_loss.replace(0, np.nan)
    out = 100.0 - (100.0 / (1.0 + rs))
    out[avg_loss == 0] = 100.0
    return out


def bollinger(close: pd.Series, n: int = 20, k: float = 2.0) -> pd.DataFrame:
    """布林带：mid / upper / lower / width。"""
    mid = ma(close, n)
    std = close.rolling(window=n, min_periods=n).std(ddof=0)
    upper = mid + k * std
    lower = mid - k * std
    width = (upper - lower) / mid.replace(0, np.nan)
    return pd.DataFrame({"mid": mid, "upper": upper, "lower": lower, "width": width})


def kdj(
    high: pd.Series, low: pd.Series, close: pd.Series, n: int = 9
) -> pd.DataFrame:
    """KDJ 指标。

    标准实现：RSV = 100 * (close - LLV) / (HHV - LLV)；K/D 用 1/3 平滑。
    """
    llv = low.rolling(window=n, min_periods=n).min()
    hhv = high.rolling(window=n, min_periods=n).max()
    rsv = (close - llv) / (hhv - llv).replace(0, np.nan) * 100.0

    k = pd.Series(np.nan, index=close.index)
    d = pd.Series(np.nan, index=close.index)
    prev_k, prev_d = 50.0, 50.0
    for i, value in enumerate(rsv):
        if pd.isna(value):
            continue
        prev_k = (2.0 / 3.0) * prev_k + (1.0 / 3.0) * value
        prev_d = (2.0 / 3.0) * prev_d + (1.0 / 3.0) * prev_k
        k.iloc[i] = prev_k
        d.iloc[i] = prev_d
    j = 3 * k - 2 * d
    return pd.DataFrame({"k": k, "d": d, "j": j})


def atr(high: pd.Series, low: pd.Series, close: pd.Series, n: int = 14) -> pd.Series:
    """平均真实波幅。"""
    prev_close = close.shift(1)
    tr = pd.concat(
        [(high - low), (high - prev_close).abs(), (low - prev_close).abs()], axis=1
    ).max(axis=1)
    return tr.rolling(window=n, min_periods=n).mean()


# ---------------------------------------------------------------------------
# 成交量 / 量价
# ---------------------------------------------------------------------------


def volume_ratio(volume: pd.Series, n: int = 5) -> pd.Series:
    """量比 = 当日成交量 / 过去 n 日均量。"""
    avg = volume.rolling(window=n, min_periods=n).mean().shift(1)
    return volume / avg.replace(0, np.nan)


def turnover_n(turnover: pd.Series, n: int) -> pd.Series:
    return turnover.rolling(window=n, min_periods=n).mean()


def n_day_high(close: pd.Series, n: int) -> pd.Series:
    """是否创 n 日新高（不含当日）。返回 0/1。"""
    high_prev = close.shift(1).rolling(window=n - 1, min_periods=n - 1).max()
    return (close > high_prev).astype("int8")


def n_day_low(close: pd.Series, n: int) -> pd.Series:
    low_prev = close.shift(1).rolling(window=n - 1, min_periods=n - 1).min()
    return (close < low_prev).astype("int8")


__all__ = [
    "atr",
    "bollinger",
    "ema",
    "kdj",
    "ma",
    "macd",
    "n_day_high",
    "n_day_low",
    "rsi",
    "turnover_n",
    "volume_ratio",
]
