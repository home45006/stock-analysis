"""单元测试：A股约束 + 成本模块。"""

from __future__ import annotations

from datetime import date

import pytest

from src.backtest.constraints import (
    TradeContext,
    aggregate_pass,
    apply_slippage,
    calc_trade_cost,
    enforce_price_limit,
    enforce_suspension,
    enforce_t_plus_1,
    exclude_new_listing,
    exclude_st,
    is_st_name,
)


def _ctx(**override: object) -> TradeContext:
    base: dict[str, object] = {
        "code": "600519",
        "action": "buy",
        "as_of": date(2025, 5, 12),
        "open_price": 100.0,
        "prev_close": 100.0,
        "is_trading": True,
        "is_st": False,
        "days_listed": 365,
        "holdings_buy_date": None,
    }
    base.update(override)
    return TradeContext(**base)


# ---------------------------------------------------------------------------
# 单条规则
# ---------------------------------------------------------------------------


def test_t_plus_1_blocks_same_day_sell() -> None:
    ctx = _ctx(action="sell", as_of=date(2025, 5, 12), holdings_buy_date=date(2025, 5, 12))
    assert enforce_t_plus_1(ctx) is False


def test_t_plus_1_allows_next_day_sell() -> None:
    ctx = _ctx(action="sell", as_of=date(2025, 5, 13), holdings_buy_date=date(2025, 5, 12))
    assert enforce_t_plus_1(ctx) is True


def test_price_limit_main_board_10pct() -> None:
    # 涨停：开盘 = 100 * 1.10
    ctx = _ctx(open_price=110.0, prev_close=100.0, code="600519")
    assert enforce_price_limit(ctx) is False
    # 略低于涨停
    ctx2 = _ctx(open_price=109.0, prev_close=100.0, code="600519")
    assert enforce_price_limit(ctx2) is True


def test_price_limit_chinext_20pct() -> None:
    # 创业板 3 开头：20% 限制
    ctx = _ctx(open_price=119.9, prev_close=100.0, code="300750")
    assert enforce_price_limit(ctx) is True
    ctx2 = _ctx(open_price=121.0, prev_close=100.0, code="300750")
    assert enforce_price_limit(ctx2) is False


def test_price_limit_star_board_20pct() -> None:
    ctx = _ctx(open_price=119.9, prev_close=100.0, code="688981")
    assert enforce_price_limit(ctx) is True


def test_suspension_blocks() -> None:
    ctx = _ctx(is_trading=False)
    assert enforce_suspension(ctx) is False


def test_st_excluded() -> None:
    assert exclude_st(_ctx(is_st=True)) is False
    assert exclude_st(_ctx(is_st=False)) is True


def test_new_listing_excluded() -> None:
    assert exclude_new_listing(_ctx(days_listed=30), min_days=60) is False
    assert exclude_new_listing(_ctx(days_listed=120), min_days=60) is True


# ---------------------------------------------------------------------------
# 聚合
# ---------------------------------------------------------------------------


def test_aggregate_pass_all_ok() -> None:
    ok, reason = aggregate_pass(_ctx())
    assert ok is True
    assert reason is None


def test_aggregate_pass_st_failure() -> None:
    ok, reason = aggregate_pass(_ctx(is_st=True))
    assert ok is False
    assert reason == "st"


def test_aggregate_pass_suspension_first() -> None:
    """优先级：suspension 先于 price_limit。"""
    ok, reason = aggregate_pass(_ctx(is_trading=False, open_price=110.0, prev_close=100.0))
    assert ok is False
    assert reason == "suspended"


# ---------------------------------------------------------------------------
# 成本
# ---------------------------------------------------------------------------


def test_calc_trade_cost_buy() -> None:
    cost = calc_trade_cost(action="buy", notional=100_000)
    # 佣金 = 100000 * 0.00025 = 25 (>=5)；印花税=0；滑点 = 100000 * 0.001 = 100
    assert cost == pytest.approx(25 + 100)


def test_calc_trade_cost_sell_includes_stamp() -> None:
    cost = calc_trade_cost(action="sell", notional=100_000)
    # 佣金 25 + 印花 50 + 滑点 100 = 175
    assert cost == pytest.approx(175)


def test_calc_trade_cost_min_commission() -> None:
    # 小额：佣金至少 5 元
    cost = calc_trade_cost(action="buy", notional=1_000, slippage=0)
    assert cost == pytest.approx(5.0)


def test_apply_slippage() -> None:
    assert apply_slippage(100.0, "buy", 0.001) == pytest.approx(100.1)
    assert apply_slippage(100.0, "sell", 0.001) == pytest.approx(99.9)


# ---------------------------------------------------------------------------
# 名称识别
# ---------------------------------------------------------------------------


def test_is_st_name() -> None:
    assert is_st_name("ST 银亿") is True
    assert is_st_name("*ST 海航") is True
    assert is_st_name("贵州茅台") is False
    assert is_st_name(None) is False  # type: ignore[arg-type]
