"""端到端测试：用 mock loader 跑一个简单的回测。"""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from src.backtest import BacktestConfig, load_run, run_backtest, save_run
from src.exceptions import BacktestDataError, BacktestValidationError
from tests.unit.strategies.conftest import MockLoader


def _trending_panel(codes: list[str], n_days: int = 200) -> pd.DataFrame:
    """构造每只股票都有明显上升趋势的面板（让 trend_ma 能产出信号）。"""
    rng = np.random.default_rng(0)
    rows = []
    start = date(2024, 1, 2)
    for code in codes:
        # 上升趋势 + 小噪声
        prices = 100 * np.exp(np.cumsum(rng.normal(0.0015, 0.015, n_days)))
        for i, p in enumerate(prices):
            d = start + timedelta(days=i)
            if d.weekday() >= 5:
                continue
            rows.append(
                {
                    "date": d,
                    "code": code,
                    "open": float(p) * 0.999,
                    "high": float(p) * 1.005,
                    "low": float(p) * 0.995,
                    "close": float(p),
                    "volume": int(2_000_000 + rng.integers(0, 500_000)),
                    "amount": float(p) * 2_000_000,
                    "turnover": 0.01,
                    "pct_change": 0.0,
                    "is_trading": 1,
                }
            )
    return pd.DataFrame(rows)


def test_run_backtest_rejects_inverted_dates() -> None:
    panel = pd.DataFrame(
        [
            {
                "date": date(2025, 5, 9),
                "code": "600519",
                "open": 100.0,
                "high": 105.0,
                "low": 99.0,
                "close": 104.0,
                "volume": 1_000_000,
                "amount": 1.0,
                "turnover": 0.0,
                "pct_change": 0.0,
                "is_trading": 1,
            }
        ]
    )
    loader = MockLoader(panel)
    cfg = BacktestConfig(
        strategy_name="trend_ma",
        start=date(2025, 12, 31),
        end=date(2025, 1, 1),
        universe=["600519"],
    )
    with pytest.raises(BacktestValidationError):
        run_backtest(cfg, loader=loader)


def test_run_backtest_empty_panel() -> None:
    panel = pd.DataFrame(columns=["date", "code", "open", "high", "low", "close", "volume"])
    loader = MockLoader(panel)
    cfg = BacktestConfig(
        strategy_name="trend_ma",
        start=date(2025, 1, 1),
        end=date(2025, 12, 31),
        universe=["600519"],
    )
    with pytest.raises(BacktestDataError):
        run_backtest(cfg, loader=loader)


def test_run_backtest_produces_equity_curve() -> None:
    panel = _trending_panel(["600519", "000001"])
    loader = MockLoader(panel)
    days = sorted(panel["date"].unique())
    cfg = BacktestConfig(
        strategy_name="trend_ma",
        strategy_params={"short_window": 5, "long_window": 20, "vol_filter": 1.0},
        start=days[30],
        end=days[-1],
        universe=["600519", "000001"],
        capital=100_000,
        max_positions=2,
        enforce_t_plus_1=False,  # 简化测试
        enforce_price_limit=False,
        exclude_st=False,
    )
    result = run_backtest(cfg, loader=loader)
    assert not result.equity_curve.empty
    # 净值曲线起点应当 ~ capital
    assert result.equity_curve.iloc[0] == pytest.approx(100_000, rel=0.01)
    assert result.metrics is not None


def test_run_backtest_persistence_roundtrip(tmp_path: Path) -> None:
    panel = _trending_panel(["600519"])
    loader = MockLoader(panel)
    days = sorted(panel["date"].unique())
    cfg = BacktestConfig(
        strategy_name="trend_ma",
        strategy_params={"vol_filter": 1.0},
        start=days[30],
        end=days[-1],
        universe=["600519"],
        capital=100_000,
        max_positions=1,
    )
    result = run_backtest(cfg, loader=loader)
    base = save_run(result, root=tmp_path / result.run_id)
    assert (base / "config.json").exists()
    assert (base / "metrics.json").exists()
    assert (base / "equity.parquet").exists()

    reloaded = load_run(result.run_id, root=base)
    assert reloaded.run_id == result.run_id
    assert reloaded.config.strategy_name == cfg.strategy_name
    pd.testing.assert_series_equal(
        reloaded.equity_curve,
        result.equity_curve,
        check_dtype=False,
        check_names=False,
    )


def test_t1_constraint_prevents_same_day_buy_and_sell() -> None:
    """构造一个会触发买入的策略 + sell 信号同日，验证 T+1 约束。"""

    # 直接测约束模块；引擎层调用约束已在 test_constraints 里覆盖
    from src.backtest.constraints import TradeContext, enforce_t_plus_1

    ctx = TradeContext(
        code="600519",
        action="sell",
        as_of=date(2025, 5, 12),
        open_price=100.0,
        prev_close=99.0,
        is_trading=True,
        holdings_buy_date=date(2025, 5, 12),
    )
    assert enforce_t_plus_1(ctx) is False


def test_report_renders_markdown() -> None:
    panel = _trending_panel(["600519"], n_days=80)
    loader = MockLoader(panel)
    days = sorted(panel["date"].unique())
    cfg = BacktestConfig(
        strategy_name="trend_ma",
        strategy_params={"vol_filter": 1.0},
        start=days[25],
        end=days[-1],
        universe=["600519"],
        capital=100_000,
        max_positions=1,
        enforce_t_plus_1=False,
    )
    result = run_backtest(cfg, loader=loader)
    from src.backtest.report import generate_markdown

    md = generate_markdown(result)
    assert "回测报告" in md
    assert cfg.strategy_name in md
    assert "夏普比" in md
