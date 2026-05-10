"""质量类：现金流、应收账款占比等。"""

from __future__ import annotations

import pandas as pd


def cash_flow_to_profit(op_cash_flow: pd.Series, net_profit: pd.Series) -> pd.Series:
    """经营现金流 / 净利润——衡量盈利质量。"""
    return op_cash_flow / net_profit.where(net_profit > 0)


def debt_ratio(total_liab: pd.Series, total_assets: pd.Series) -> pd.Series:
    return total_liab / total_assets.where(total_assets > 0)


__all__ = ["cash_flow_to_profit", "debt_ratio"]
