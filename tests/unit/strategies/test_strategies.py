"""单元测试：4 个策略 + 自动发现机制。"""

from __future__ import annotations

from typing import Any

import pandas as pd
import pytest

from src.strategies import discover_strategies, get_strategy
from src.strategies.industry_rotation import IndustryRotation
from src.strategies.macd_momentum import MACDMomentum
from src.strategies.oversold_rebound import OversoldRebound
from src.strategies.trend_ma import TrendMA

# ---------------------------------------------------------------------------
# 自动发现
# ---------------------------------------------------------------------------


def test_discover_finds_all_four() -> None:
    registry = discover_strategies()
    assert {"trend_ma", "macd_momentum", "oversold_rebound", "industry_rotation"}.issubset(
        registry.keys()
    )


def test_get_strategy_unknown_raises() -> None:
    with pytest.raises(KeyError):
        get_strategy("nonexistent")


# ---------------------------------------------------------------------------
# 通用合约
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "cls",
    [TrendMA, MACDMomentum, OversoldRebound, IndustryRotation],
)
def test_strategy_basic_contract(cls: Any) -> None:
    s = cls()
    assert isinstance(s.name, str) and s.name
    assert isinstance(s.version, str)
    assert s.params is not None
    h1 = s.params_hash()
    h2 = s.params_hash()
    assert h1 == h2  # idempotent


@pytest.mark.parametrize(
    "cls",
    [TrendMA, MACDMomentum, OversoldRebound, IndustryRotation],
)
def test_strategy_params_hash_changes_with_params(cls: Any) -> None:
    schema = cls.config_schema()
    fields = list(schema.model_fields.keys())
    if not fields or fields == ["universe"]:
        return  # 跳过没有可调参数的策略
    # 找一个非 universe 的字段，改一下
    target = next(f for f in fields if f != "universe")
    s1 = cls()
    default = s1.params.model_dump()[target]
    new_value = (default + 1) if isinstance(default, int) else (default * 2 if default else 0.5)
    s2 = cls({target: new_value})
    assert s1.params_hash() != s2.params_hash()


# ---------------------------------------------------------------------------
# TrendMA 逻辑测试
# ---------------------------------------------------------------------------


def test_trend_ma_returns_signalset(loader_3stock: Any) -> None:
    s = TrendMA({"short_window": 5, "long_window": 20, "vol_filter": 1.0}, loader=loader_3stock)
    target = sorted(loader_3stock._panel["date"].unique())[-1]
    sigset = s.generate_signals(target)
    assert sigset.strategy_name == "trend_ma"
    assert sigset.as_of == target
    # 信号都是 buy
    for sig in sigset.signals:
        assert sig.action == "buy"
        assert 0 <= sig.score <= 100
        assert "ma_short" in sig.reason


def test_trend_ma_describe_returns_chinese(loader_3stock: Any) -> None:
    s = TrendMA(loader=loader_3stock)
    from src.strategies.base import Signal

    sig = Signal(
        code="600519",
        action="buy",
        score=80,
        reason={"ma_short": 100.0, "ma_long": 95.0, "vol_ratio": 2.0, "gap_pct": 0.05},
    )
    text = s.describe(sig)
    assert "600519" in text
    assert "MA" in text


# ---------------------------------------------------------------------------
# 无未来函数：用 t 时刻的截面数据 与 用 t+1 数据再切回 t 应当一致
# ---------------------------------------------------------------------------


def test_strategies_no_lookahead(loader_3stock: Any, panel_3stock_200day: pd.DataFrame) -> None:
    target = sorted(panel_3stock_200day["date"].unique())[100]
    full_loader = loader_3stock
    partial_panel = panel_3stock_200day[panel_3stock_200day["date"] <= target]
    # 用 partial loader（只有截止 target 的数据）
    from tests.unit.strategies.conftest import MockLoader

    partial_loader = MockLoader(partial_panel)

    for cls in [TrendMA, MACDMomentum, OversoldRebound, IndustryRotation]:
        s_full = cls(loader=full_loader)
        s_part = cls(loader=partial_loader)
        sig_full = s_full.generate_signals(target)
        sig_part = s_part.generate_signals(target)
        codes_full = sorted(s.code for s in sig_full.signals)
        codes_part = sorted(s.code for s in sig_part.signals)
        assert codes_full == codes_part, f"{cls.__name__} 疑似有未来函数: {codes_full} vs {codes_part}"
