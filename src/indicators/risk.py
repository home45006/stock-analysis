"""风控类因子：波动率、流动性、回撤。"""

from __future__ import annotations

import numpy as np
import pandas as pd


def realized_vol(close: pd.Series, n: int = 20, annualize: bool = True) -> pd.Series:
    """已实现波动率（对数收益的标准差）。

    Args:
        close: 收盘价序列
        n: 滚动窗口（交易日）
        annualize: 是否年化（按 252 日换算）
    """
    log_ret = np.log(close / close.shift(1))
    vol = log_ret.rolling(window=n, min_periods=n).std(ddof=0)
    if annualize:
        vol = vol * np.sqrt(252)
    return vol


def avg_amount(amount: pd.Series, n: int = 20) -> pd.Series:
    """过去 n 日平均成交额（流动性）。"""
    return amount.rolling(window=n, min_periods=n).mean()


def turnover_zscore(turnover: pd.Series, n: int = 60) -> pd.Series:
    """换手率相对自身近 n 日的 z-score。"""
    rolling = turnover.rolling(window=n, min_periods=max(n // 4, 10))
    return (turnover - rolling.mean()) / rolling.std(ddof=0).replace(0, np.nan)


def max_drawdown(close: pd.Series, n: int = 60) -> pd.Series:
    """近 n 日内的最大回撤。"""
    rolling_max = close.rolling(window=n, min_periods=n).max()
    drawdown = (close - rolling_max) / rolling_max
    return drawdown.rolling(window=n, min_periods=1).min()


def downside_vol(close: pd.Series, n: int = 20) -> pd.Series:
    """下行波动率（仅取负收益）。"""
    log_ret = np.log(close / close.shift(1))
    neg = log_ret.where(log_ret < 0, 0.0)
    return neg.rolling(window=n, min_periods=n).std(ddof=0) * np.sqrt(252)


__all__ = [
    "avg_amount",
    "downside_vol",
    "max_drawdown",
    "realized_vol",
    "turnover_zscore",
]
