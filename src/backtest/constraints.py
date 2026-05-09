"""A股交易约束模块。

每个约束是一个轻量的可调用对象：``check(action, ctx) -> bool``。
回测引擎在下单前依次过滤；任何 false 的约束都会阻止该笔下单。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Literal

ActionType = Literal["buy", "sell"]


@dataclass(frozen=True)
class TradeContext:
    """下单上下文。"""

    code: str
    action: ActionType
    as_of: date
    open_price: float
    prev_close: float
    is_trading: bool
    is_st: bool = False
    days_listed: int = 9999
    holdings_buy_date: date | None = None  # 当前持仓的买入日


# ---------------------------------------------------------------------------
# 约束实现
# ---------------------------------------------------------------------------


def enforce_t_plus_1(ctx: TradeContext) -> bool:
    """T+1：当日买入的不能当日卖出。"""
    if ctx.action != "sell":
        return True
    if ctx.holdings_buy_date is None:
        return True
    return ctx.as_of > ctx.holdings_buy_date


def _price_limit(prev_close: float, code: str) -> float:
    """A股涨跌停幅度。主板/中小板 10%；创业板/科创板 20%；ST 5%。

    粗略判断：6/0 开头主板（10%）；3 开头 = 创业板（20%）；688 = 科创板（20%）；
    8 开头 = 北交所（30%）。
    """
    if code.startswith("688") or code.startswith("3"):
        return prev_close * 0.20
    if code.startswith("8"):
        return prev_close * 0.30
    return prev_close * 0.10


def enforce_price_limit(ctx: TradeContext) -> bool:
    """涨跌停拒单：若开盘价已经触及涨/跌停，无法成交。"""
    limit = _price_limit(ctx.prev_close, ctx.code)
    if ctx.action == "buy":
        return ctx.open_price < ctx.prev_close + limit - 1e-6
    return ctx.open_price > ctx.prev_close - limit + 1e-6


def enforce_suspension(ctx: TradeContext) -> bool:
    """停牌跳过。"""
    return ctx.is_trading


def exclude_st(ctx: TradeContext) -> bool:
    return not ctx.is_st


def exclude_new_listing(ctx: TradeContext, *, min_days: int = 60) -> bool:
    return ctx.days_listed >= min_days


# ---------------------------------------------------------------------------
# 成本
# ---------------------------------------------------------------------------


def calc_trade_cost(
    *,
    action: ActionType,
    notional: float,
    fee_rate: float = 0.00025,
    fee_min: float = 5.0,
    stamp_duty: float = 0.0005,
    slippage: float = 0.001,
) -> float:
    """计算单笔交易总成本（佣金 + 印花税 + 滑点）。"""
    commission = max(notional * fee_rate, fee_min)
    duty = notional * stamp_duty if action == "sell" else 0.0
    slip = notional * slippage
    return commission + duty + slip


def apply_slippage(price: float, action: ActionType, slippage: float) -> float:
    if action == "buy":
        return price * (1 + slippage)
    return price * (1 - slippage)


__all__ = [
    "TradeContext",
    "apply_slippage",
    "calc_trade_cost",
    "enforce_price_limit",
    "enforce_suspension",
    "enforce_t_plus_1",
    "exclude_new_listing",
    "exclude_st",
]


def is_st_name(name: str) -> bool:
    """简单判断股票名称是否包含 ST 标记。"""
    if not isinstance(name, str):
        return False
    upper = name.upper()
    return "ST" in upper or "*ST" in upper


def aggregate_pass(
    ctx: TradeContext,
    *,
    enforce_t1: bool = True,
    enforce_limits: bool = True,
    enforce_susp: bool = True,
    exclude_st_flag: bool = True,
    new_listing_min_days: int = 60,
) -> tuple[bool, str | None]:
    """对一个 trade context 跑全部约束；返回 (是否通过, 失败原因)。"""
    if enforce_susp and not enforce_suspension(ctx):
        return False, "suspended"
    if enforce_limits and not enforce_price_limit(ctx):
        return False, "price_limit"
    if enforce_t1 and not enforce_t_plus_1(ctx):
        return False, "t_plus_1"
    if exclude_st_flag and not exclude_st(ctx):
        return False, "st"
    if not exclude_new_listing(ctx, min_days=new_listing_min_days):
        return False, "new_listing"
    return True, None
