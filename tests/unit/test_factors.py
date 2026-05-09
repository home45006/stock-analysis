"""单元测试：因子 orchestrator。"""

from __future__ import annotations

from datetime import date, timedelta

import numpy as np
import pandas as pd
import pytest

from src.factors import DEFAULT_FACTORS, FactorSpec, compute_factors, factor_coverage


def _make_panel(codes: list[str], n_days: int = 100, seed: int = 0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    rows = []
    base = date(2025, 1, 2)
    for code in codes:
        prices = 100 * np.exp(np.cumsum(rng.normal(0, 0.01, n_days)))
        for i, p in enumerate(prices):
            d = base + timedelta(days=i)
            rows.append(
                {
                    "date": d,
                    "code": code,
                    "open": float(p) * 0.99,
                    "high": float(p) * 1.01,
                    "low": float(p) * 0.98,
                    "close": float(p),
                    "volume": int(1_000_000 + rng.integers(-100_000, 100_000)),
                    "amount": float(p) * 1_000_000,
                    "turnover": 0.01,
                    "pct_change": 0.0,
                    "is_trading": 1,
                }
            )
    return pd.DataFrame(rows)


def test_compute_factors_returns_required_columns() -> None:
    panel = _make_panel(["600519"], n_days=120)
    out = compute_factors(panel)
    # 包含 date / code 与全部默认因子列
    expected = {"date", "code", *(f.name for f in DEFAULT_FACTORS)}
    assert expected.issubset(set(out.columns))
    assert len(out) > 0


def test_compute_factors_filters_by_as_of() -> None:
    panel = _make_panel(["600519"], n_days=80)
    target = panel["date"].max()
    out = compute_factors(panel, as_of=target)
    assert (out["date"] == target).all()


def test_compute_factors_handles_multiple_codes() -> None:
    panel = _make_panel(["600519", "000001", "000002"], n_days=60)
    out = compute_factors(panel)
    assert set(out["code"].unique()) == {"600519", "000001", "000002"}


def test_compute_factors_no_lookahead() -> None:
    """关键检查：单只股票数据扩展不影响早期日期的因子值。"""
    panel = _make_panel(["600519"], n_days=80)
    target_date = panel["date"].iloc[40]

    out_full = compute_factors(panel)
    out_partial = compute_factors(panel[panel["date"] <= target_date])

    a = out_full[out_full["date"] == target_date].iloc[0]
    b = out_partial[out_partial["date"] == target_date].iloc[0]

    # 因子在同一日期、同一股票上应当数值相同（允许 NaN==NaN）
    for col in ("tech_ma5", "tech_ma20", "tech_rsi14"):
        if pd.isna(a[col]) and pd.isna(b[col]):
            continue
        assert a[col] == pytest.approx(b[col]), f"未来函数嫌疑: {col}"


def test_factor_coverage_report() -> None:
    panel = _make_panel(["600519"], n_days=100)
    out = compute_factors(panel)
    cov = factor_coverage(out)
    assert {"factor", "coverage", "non_null", "total"}.issubset(cov.columns)
    # 长窗口因子（如 risk_max_dd60）覆盖率会偏低，但都应当在 [0, 1]
    assert (cov["coverage"] >= 0).all() and (cov["coverage"] <= 1).all()


def test_compute_factors_empty_input() -> None:
    out = compute_factors(pd.DataFrame())
    assert out.empty
    assert "date" in out.columns


def test_custom_factor_spec() -> None:
    """用户自定义因子能正确接入。"""
    spec = FactorSpec(
        name="my_close_x2", fn=lambda df: df["close"] * 2, category="custom"
    )
    panel = _make_panel(["600519"], n_days=40)
    out = compute_factors(panel, factors=[spec])
    assert "my_close_x2" in out.columns
    # 第一行的 my_close_x2 = close * 2
    first = out.iloc[0]
    panel_first = panel.sort_values(["code", "date"]).iloc[0]
    assert first["my_close_x2"] == pytest.approx(panel_first["close"] * 2)
