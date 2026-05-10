"""单元测试：kline_daily_qfq 校验规则。"""

from __future__ import annotations

from datetime import date

import pandas as pd

from src.data.validator import validate
from src.data.validator.core import Severity


def _ok_row(**override: object) -> dict[str, object]:
    base: dict[str, object] = {
        "date": date(2025, 5, 9),
        "code": "600519",
        "open": 1700.0,
        "high": 1720.0,
        "low": 1695.0,
        "close": 1715.0,
        "volume": 1_000_000,
        "amount": 1_715_000_000.0,
        "turnover": 0.01,
        "pct_change": 0.012,
        "is_trading": 1,
    }
    base.update(override)
    return base


def test_valid_dataframe_passes_all_hard() -> None:
    df = pd.DataFrame([_ok_row(), _ok_row(date=date(2025, 5, 12))])
    result = validate(df, schema_name="kline_daily_qfq")
    assert result.ok
    assert not result.hard


def test_k1_null_date() -> None:
    df = pd.DataFrame([_ok_row(date=None)])
    result = validate(df, schema_name="kline_daily_qfq")
    assert any(v.rule_id == "K1" and v.severity is Severity.HARD for v in result.violations)


def test_k2_invalid_code() -> None:
    df = pd.DataFrame([_ok_row(code="ABC123")])
    assert any(v.rule_id == "K2" for v in validate(df, schema_name="kline_daily_qfq").violations)


def test_k3_negative_close() -> None:
    df = pd.DataFrame([_ok_row(close=-1)])
    assert any(v.rule_id == "K3" for v in validate(df, schema_name="kline_daily_qfq").violations)


def test_k4_high_below_close() -> None:
    df = pd.DataFrame([_ok_row(high=10, low=5, open=8, close=20)])
    assert any(v.rule_id == "K4" for v in validate(df, schema_name="kline_daily_qfq").violations)


def test_k5_high_lt_low() -> None:
    df = pd.DataFrame([_ok_row(high=10, low=20)])
    rids = {v.rule_id for v in validate(df, schema_name="kline_daily_qfq").violations}
    # K4 也会被触发，但 K5 必须出现
    assert "K5" in rids


def test_k6_negative_volume() -> None:
    df = pd.DataFrame([_ok_row(volume=-1)])
    assert any(v.rule_id == "K6" for v in validate(df, schema_name="kline_daily_qfq").violations)


def test_k7_trading_with_zero_volume() -> None:
    df = pd.DataFrame([_ok_row(volume=0, is_trading=1)])
    rids = {v.rule_id for v in validate(df, schema_name="kline_daily_qfq").violations}
    assert "K7" in rids


def test_k7_suspended_zero_volume_ok() -> None:
    """停牌当日 volume=0 是合法的。"""
    df = pd.DataFrame([_ok_row(volume=0, is_trading=0, amount=0.0)])
    result = validate(df, schema_name="kline_daily_qfq")
    # 可能 K6 等其他不会触发
    assert "K7" not in {v.rule_id for v in result.violations}


def test_k8_duplicate_pk() -> None:
    df = pd.DataFrame([_ok_row(), _ok_row()])
    rids = {v.rule_id for v in validate(df, schema_name="kline_daily_qfq").violations}
    assert "K8" in rids


def test_k9_excessive_pct_change_soft() -> None:
    df = pd.DataFrame([_ok_row(pct_change=0.5)])
    result = validate(df, schema_name="kline_daily_qfq")
    soft_rids = {v.rule_id for v in result.soft}
    assert "K9" in soft_rids
    # K9 是 SOFT，不影响 ok
    assert result.ok


def test_k10_volume_amount_inconsistent_soft() -> None:
    df = pd.DataFrame([_ok_row(volume=1_000_000, amount=0)])
    result = validate(df, schema_name="kline_daily_qfq")
    assert "K10" in {v.rule_id for v in result.soft}
