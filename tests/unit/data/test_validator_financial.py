"""单元测试：financial 表 F1-F5 校验。"""

from __future__ import annotations

from datetime import date

import pandas as pd

from src.data.validator import validate


def _ok_row(**override: object) -> dict[str, object]:
    base: dict[str, object] = {
        "code": "600519",
        "period": "2025Q1",
        "ann_date": date(2025, 4, 28),
        "revenue": 1_000_000_000.0,
        "net_profit": 200_000_000.0,
        "op_profit": 250_000_000.0,
        "total_assets": 5_000_000_000.0,
        "total_liab": 2_000_000_000.0,
        "total_equity": 3_000_000_000.0,
        "op_cash_flow": 300_000_000.0,
        "eps": 1.5,
        "roe": 0.067,
    }
    base.update(override)
    return base


def test_valid_financial_passes() -> None:
    df = pd.DataFrame([_ok_row()])
    result = validate(df, schema_name="financial")
    assert result.ok


def test_f1_invalid_period() -> None:
    df = pd.DataFrame([_ok_row(period="2025-Q5")])
    assert any(v.rule_id == "F1" for v in validate(df, schema_name="financial").violations)


def test_f2_ann_before_period_end() -> None:
    df = pd.DataFrame([_ok_row(ann_date=date(2025, 1, 10))])  # 2025Q1 结束 3-31
    assert any(v.rule_id == "F2" for v in validate(df, schema_name="financial").violations)


def test_f3_balance_violation() -> None:
    df = pd.DataFrame([_ok_row(total_liab=2_000_000_000.0, total_equity=2_000_000_000.0)])
    # 等式不成立：5B != 4B
    assert any(v.rule_id == "F3" for v in validate(df, schema_name="financial").violations)


def test_f4_zero_total_assets() -> None:
    df = pd.DataFrame([_ok_row(total_assets=0.0, total_liab=0.0, total_equity=0.0)])
    assert any(v.rule_id == "F4" for v in validate(df, schema_name="financial").violations)


def test_f5_duplicate_pk() -> None:
    df = pd.DataFrame([_ok_row(), _ok_row()])
    assert any(v.rule_id == "F5" for v in validate(df, schema_name="financial").violations)
