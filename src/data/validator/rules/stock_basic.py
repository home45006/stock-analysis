"""stock_basic 表校验规则（B1-B3 HARD）。"""

from __future__ import annotations

import re

import pandas as pd

from src.data.validator.core import Severity, Violation, register_rule

SCHEMA = "stock_basic"
_CODE_RE = re.compile(r"^\d{6}$")
_EXCHANGE_PREFIX = {"SH": ("6",), "SZ": ("0", "3"), "BJ": ("4", "8")}


@register_rule(SCHEMA, "B1", Severity.HARD, "code 6 位且与 exchange 一致")
def _b1_code_exchange(df: pd.DataFrame) -> Violation | None:
    if "code" not in df.columns or "exchange" not in df.columns:
        return Violation("B1", Severity.HARD, "missing code/exchange")
    bad_format = ~df["code"].astype(str).str.match(_CODE_RE, na=False)
    if bad_format.any():
        return Violation(
            "B1",
            Severity.HARD,
            f"{bad_format.sum()} rows with invalid code format",
            df[bad_format].head(5),
        )

    def _matches(row: pd.Series) -> bool:
        prefixes = _EXCHANGE_PREFIX.get(str(row["exchange"]).upper())
        if not prefixes:
            return False
        return str(row["code"])[0] in prefixes

    mismatched = ~df.apply(_matches, axis=1)
    if mismatched.any():
        return Violation(
            "B1",
            Severity.HARD,
            f"{mismatched.sum()} rows where code prefix mismatches exchange",
            df[mismatched].head(5),
        )
    return None


@register_rule(SCHEMA, "B2", Severity.HARD, "total_share >= float_share > 0")
def _b2_share(df: pd.DataFrame) -> Violation | None:
    if "total_share" not in df.columns or "float_share" not in df.columns:
        return None
    bad = df[(df["float_share"].fillna(0) <= 0) | (df["total_share"] < df["float_share"])]
    if not bad.empty:
        return Violation("B2", Severity.HARD, f"{len(bad)} rows fail share check", bad.head(5))
    return None


@register_rule(SCHEMA, "B3", Severity.HARD, "list_date <= today，delist_date >= list_date")
def _b3_dates(df: pd.DataFrame) -> Violation | None:
    if "list_date" not in df.columns:
        return None
    today = pd.Timestamp.utcnow().tz_convert("Asia/Shanghai").normalize().date()
    listed = pd.to_datetime(df["list_date"], errors="coerce").dt.date
    bad_listed = df[listed > today]
    if not bad_listed.empty:
        return Violation(
            "B3", Severity.HARD, f"{len(bad_listed)} rows with future list_date", bad_listed.head(5)
        )
    if "delist_date" in df.columns:
        delisted = pd.to_datetime(df["delist_date"], errors="coerce").dt.date
        bad_del = df[delisted.notna() & (delisted < listed)]
        if not bad_del.empty:
            return Violation(
                "B3",
                Severity.HARD,
                f"{len(bad_del)} rows where delist < list",
                bad_del.head(5),
            )
    return None


__all__ = ["SCHEMA"]
