"""单元测试：Metrics 计算。"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from src.backtest.metrics import compute_metrics


def _equity_from_returns(rets: list[float]) -> pd.Series:
    return pd.Series([1.0] + list(np.cumprod([1 + r for r in rets])))


def test_metrics_empty_input() -> None:
    m = compute_metrics(pd.Series(dtype=float))
    assert m.total_return == 0.0
    assert m.sharpe == 0.0


def test_total_and_annual_return() -> None:
    # 一年涨 20%
    eq = pd.Series(np.linspace(1.0, 1.2, num=252))
    m = compute_metrics(eq)
    assert m.total_return == pytest.approx(0.2, rel=1e-6)
    # 大约 20% 年化
    assert 0.18 < m.annual_return < 0.22


def test_max_drawdown_negative() -> None:
    eq = pd.Series([1.0, 1.1, 1.2, 1.0, 0.9, 1.05])
    m = compute_metrics(eq)
    # 最高点 1.2 -> 最低点 0.9，回撤 = (0.9 - 1.2) / 1.2 = -0.25
    assert m.max_drawdown == pytest.approx(-0.25, rel=1e-3)
    assert m.max_drawdown_duration > 0


def test_sharpe_zero_when_volatility_zero() -> None:
    eq = pd.Series(np.full(50, 1.0))
    m = compute_metrics(eq)
    # 无波动 -> sharpe = 0（dev/0 protected）
    assert m.sharpe == 0.0
    assert m.volatility == 0.0


def test_metrics_with_benchmark() -> None:
    rng = np.random.default_rng(0)
    eq_rets = rng.normal(0.0005, 0.01, 252)
    bench_rets = rng.normal(0.0003, 0.012, 252)
    idx = pd.bdate_range("2024-01-01", periods=252)
    eq = pd.Series(np.cumprod(1 + eq_rets), index=idx)
    bench = pd.Series(np.cumprod(1 + bench_rets), index=idx)
    m = compute_metrics(eq, benchmark=bench)
    # information ratio / beta 应当被计算（非 NaN）
    assert not np.isnan(m.beta)
    assert not np.isnan(m.information_ratio)


def test_metrics_with_trades_winrate() -> None:
    eq = pd.Series([1.0, 1.1, 1.2, 1.15, 1.3])
    trades = pd.DataFrame(
        {
            "pnl": [100, -50, 200, -30],
            "holding_days": [10, 5, 20, 7],
            "notional": [10000, 8000, 12000, 5000],
        }
    )
    m = compute_metrics(eq, trades=trades)
    # 胜率 = 2/4 = 0.5
    assert m.win_rate == pytest.approx(0.5)
    assert m.trade_count == 4
    # 盈亏比 = avg_win / abs(avg_loss) = 150 / 40 = 3.75
    assert m.profit_loss_ratio == pytest.approx(3.75, rel=1e-3)
