"""financial 财务表校验规则（F1-F5 HARD）。"""

from __future__ import annotations

import re
from datetime import date

import pandas as pd

from src.data.validator.core import Severity, Violation, register_rule

SCHEMA = "financial"
_PERIOD_RE = re.compile(r"^\d{4}Q[1-4]$")


@register_rule(SCHEMA, "F1", Severity.HARD, "period 格式 YYYY[Q1|Q2|Q3|Q4]")
def _f1_period_format(df: pd.DataFrame) -> Violation | None:
    if "period" not in df.columns:
        return Violation("F1", Severity.HARD, "missing column: period")
    bad = df[~df["period"].astype(str).str.match(_PERIOD_RE, na=False)]
    if not bad.empty:
        return Violation(
            "F1", Severity.HARD, f"{len(bad)} rows with invalid period", bad.head(5)
        )
    return None


def _period_end(period: str) -> date:
    year = int(period[:4])
    q = int(period[5])
    return {1: date(year, 3, 31), 2: date(year, 6, 30), 3: date(year, 9, 30), 4: date(year, 12, 31)}[
        q
    ]


@register_rule(SCHEMA, "F2", Severity.HARD, "ann_date >= 报告期最后一天")
def _f2_ann_after_period(df: pd.DataFrame) -> Violation | None:
    if "ann_date" not in df.columns or "period" not in df.columns:
        return None
    if df.empty:
        return None
    valid = df[df["period"].astype(str).str.match(_PERIOD_RE, na=False)].copy()
    if valid.empty:
        return None
    valid["_period_end"] = valid["period"].map(_period_end)
    bad = valid[pd.to_datetime(valid["ann_date"]).dt.date < valid["_period_end"]]
    if not bad.empty:
        return Violation(
            "F2", Severity.HARD, f"{len(bad)} rows ann_date earlier than period end", bad.head(5)
        )
    return None


@register_rule(SCHEMA, "F3", Severity.HARD, "total_assets ≈ total_liab + total_equity (容差 0.5%)")
def _f3_balance(df: pd.DataFrame) -> Violation | None:
    cols = {"total_assets", "total_liab", "total_equity"}
    if not cols.issubset(df.columns):
        return None
    diff = (df["total_liab"].fillna(0) + df["total_equity"].fillna(0) - df["total_assets"]).abs()
    tol = df["total_assets"].abs() * 0.005
    bad = df[diff > tol]
    if not bad.empty:
        return Violation(
            "F3", Severity.HARD, f"{len(bad)} rows fail balance equation", bad.head(5)
        )
    return None


@register_rule(SCHEMA, "F4", Severity.HARD, "total_assets > 0")
def _f4_total_assets_positive(df: pd.DataFrame) -> Violation | None:
    if "total_assets" not in df.columns:
        return None
    bad = df[(df["total_assets"].fillna(0) <= 0)]
    if not bad.empty:
        return Violation(
            "F4", Severity.HARD, f"{len(bad)} rows with total_assets <= 0", bad.head(5)
        )
    return None


@register_rule(SCHEMA, "F5", Severity.HARD, "(code, period) 不可重复")
def _f5_unique_pk(df: pd.DataFrame) -> Violation | None:
    if "code" not in df.columns or "period" not in df.columns:
        return None
    dup = df[df.duplicated(subset=["code", "period"], keep=False)]
    if not dup.empty:
        return Violation(
            "F5", Severity.HARD, f"{len(dup)} duplicate (code, period)", dup.head(5)
        )
    return None


__all__ = ["SCHEMA"]
