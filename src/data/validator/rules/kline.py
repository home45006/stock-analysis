"""kline_daily_qfq 校验规则。

K1-K8 是 HARD 规则；K9-K12 是 SOFT；K13 是 INFO。
对应 ``docs/03_data/DATA_QUALITY_RULES.md``。
"""

from __future__ import annotations

import re

import pandas as pd

from src.data.validator.core import Severity, Violation, register_rule

SCHEMA = "kline_daily_qfq"
_CODE_RE = re.compile(r"^\d{6}$")


@register_rule(SCHEMA, "K1", Severity.HARD, "date 不为空")
def _k1_date_not_null(df: pd.DataFrame) -> Violation | None:
    if "date" not in df.columns:
        return Violation("K1", Severity.HARD, "missing column: date")
    null = df[df["date"].isna()]
    if not null.empty:
        return Violation("K1", Severity.HARD, f"{len(null)} rows with null date", null.head(5))
    return None


@register_rule(SCHEMA, "K2", Severity.HARD, "code 为 6 位数字字符串")
def _k2_code_format(df: pd.DataFrame) -> Violation | None:
    if "code" not in df.columns:
        return Violation("K2", Severity.HARD, "missing column: code")
    bad_mask = ~df["code"].astype(str).str.match(_CODE_RE, na=False)
    bad = df[bad_mask]
    if not bad.empty:
        return Violation("K2", Severity.HARD, f"{len(bad)} rows with invalid code", bad.head(5))
    return None


@register_rule(SCHEMA, "K3", Severity.HARD, "OHLC 不为空且 > 0")
def _k3_ohlc_positive(df: pd.DataFrame) -> Violation | None:
    cols = ["open", "high", "low", "close"]
    missing = [c for c in cols if c not in df.columns]
    if missing:
        return Violation("K3", Severity.HARD, f"missing columns: {missing}")
    bad = df[(df[cols] <= 0).any(axis=1) | df[cols].isna().any(axis=1)]
    if not bad.empty:
        return Violation(
            "K3", Severity.HARD, f"{len(bad)} rows with invalid OHLC", bad[cols].head(5)
        )
    return None


@register_rule(SCHEMA, "K4", Severity.HARD, "high >= max(open, close) 且 low <= min(open, close)")
def _k4_high_low_envelope(df: pd.DataFrame) -> Violation | None:
    cols = ["open", "high", "low", "close"]
    if any(c not in df.columns for c in cols):
        return None  # K3 会先报
    upper = df[["open", "close"]].max(axis=1)
    lower = df[["open", "close"]].min(axis=1)
    bad = df[(df["high"] < upper) | (df["low"] > lower)]
    if not bad.empty:
        return Violation(
            "K4", Severity.HARD, f"{len(bad)} rows with high/low envelope violation", bad.head(5)
        )
    return None


@register_rule(SCHEMA, "K5", Severity.HARD, "high >= low")
def _k5_high_ge_low(df: pd.DataFrame) -> Violation | None:
    if "high" not in df.columns or "low" not in df.columns:
        return None
    bad = df[df["high"] < df["low"]]
    if not bad.empty:
        return Violation("K5", Severity.HARD, f"{len(bad)} rows where high < low", bad.head(5))
    return None


@register_rule(SCHEMA, "K6", Severity.HARD, "volume >= 0, amount >= 0")
def _k6_volume_amount_nonneg(df: pd.DataFrame) -> Violation | None:
    issues = []
    if "volume" in df.columns and (df["volume"] < 0).any():
        issues.append("volume<0")
    if "amount" in df.columns and (df["amount"] < 0).any():
        issues.append("amount<0")
    if issues:
        return Violation("K6", Severity.HARD, f"negative values: {issues}")
    return None


@register_rule(SCHEMA, "K7", Severity.HARD, "is_trading=1 时 volume > 0")
def _k7_trading_has_volume(df: pd.DataFrame) -> Violation | None:
    if "is_trading" not in df.columns or "volume" not in df.columns:
        return None
    bad = df[(df["is_trading"] == 1) & (df["volume"] <= 0)]
    if not bad.empty:
        return Violation(
            "K7", Severity.HARD, f"{len(bad)} trading rows with non-positive volume", bad.head(5)
        )
    return None


@register_rule(SCHEMA, "K8", Severity.HARD, "(date, code) 不可重复")
def _k8_unique_pk(df: pd.DataFrame) -> Violation | None:
    if "date" not in df.columns or "code" not in df.columns:
        return None
    dup = df[df.duplicated(subset=["date", "code"], keep=False)]
    if not dup.empty:
        return Violation(
            "K8", Severity.HARD, f"{len(dup)} duplicate (date, code) rows", dup.head(5)
        )
    return None


# ---------------------------------------------------------------------------
# SOFT
# ---------------------------------------------------------------------------


@register_rule(SCHEMA, "K9", Severity.SOFT, "|pct_change| <= 11%（含一档容错）")
def _k9_daily_limit(df: pd.DataFrame) -> Violation | None:
    if "pct_change" not in df.columns:
        return None
    bad = df[df["pct_change"].abs() > 0.11 + 0.005]
    if not bad.empty:
        return Violation(
            "K9",
            Severity.SOFT,
            f"{len(bad)} rows beyond ±11% (suspect adjust error)",
            bad.head(5),
        )
    return None


@register_rule(SCHEMA, "K10", Severity.SOFT, "volume>0 但 amount=0 或反之")
def _k10_volume_amount_consistent(df: pd.DataFrame) -> Violation | None:
    if "volume" not in df.columns or "amount" not in df.columns:
        return None
    bad = df[((df["volume"] > 0) & (df["amount"] == 0)) | ((df["volume"] == 0) & (df["amount"] > 0))]
    if not bad.empty:
        return Violation(
            "K10",
            Severity.SOFT,
            f"{len(bad)} rows with volume/amount inconsistency",
            bad.head(5),
        )
    return None


__all__ = ["SCHEMA"]
