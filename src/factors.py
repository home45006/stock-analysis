"""因子计算 orchestrator。

把分散在 indicators / fundamentals / sentiment 里的函数串起来，按
"日期 × 股票" 的截面输出 ``factors_daily.parquet``。

设计要点：

- 输入：长面板 (date, code, OHLCV...) + 可选基本面/资金面数据
- 输出：截面宽表 (date, code, factor_a, factor_b, ...)
- 严格按 as_of 对齐——计算因子时只能看 ``date <= as_of`` 的数据
- 单只股票按时间序列计算，再 pivot 成截面
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import date, datetime

import pandas as pd
from loguru import logger

from src.indicators import risk as risk_mod
from src.indicators import technical as tech

# ---------------------------------------------------------------------------
# 因子规约
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class FactorSpec:
    """单个因子的元描述。"""

    name: str  # 输出列名（如 tech_ma5）
    fn: Callable[[pd.DataFrame], pd.Series]
    inputs: tuple[str, ...] = ("close",)
    category: str = "tech"

    def __call__(self, df: pd.DataFrame) -> pd.Series:
        return self.fn(df)


# ---------------------------------------------------------------------------
# 默认因子集合
# ---------------------------------------------------------------------------


def _ma(n: int) -> Callable[[pd.DataFrame], pd.Series]:
    def _f(df: pd.DataFrame) -> pd.Series:
        return tech.ma(df["close"], n)

    return _f


def _ema(n: int) -> Callable[[pd.DataFrame], pd.Series]:
    def _f(df: pd.DataFrame) -> pd.Series:
        return tech.ema(df["close"], n)

    return _f


def _rsi(n: int) -> Callable[[pd.DataFrame], pd.Series]:
    def _f(df: pd.DataFrame) -> pd.Series:
        return tech.rsi(df["close"], n)

    return _f


def _atr(n: int) -> Callable[[pd.DataFrame], pd.Series]:
    def _f(df: pd.DataFrame) -> pd.Series:
        return tech.atr(df["high"], df["low"], df["close"], n)

    return _f


def _macd_dif() -> Callable[[pd.DataFrame], pd.Series]:
    def _f(df: pd.DataFrame) -> pd.Series:
        return tech.macd(df["close"])["dif"]

    return _f


def _macd_hist() -> Callable[[pd.DataFrame], pd.Series]:
    def _f(df: pd.DataFrame) -> pd.Series:
        return tech.macd(df["close"])["hist"]

    return _f


def _vol_ratio() -> Callable[[pd.DataFrame], pd.Series]:
    def _f(df: pd.DataFrame) -> pd.Series:
        return tech.volume_ratio(df["volume"])

    return _f


def _new_high(n: int) -> Callable[[pd.DataFrame], pd.Series]:
    def _f(df: pd.DataFrame) -> pd.Series:
        return tech.n_day_high(df["close"], n)

    return _f


def _vol(n: int) -> Callable[[pd.DataFrame], pd.Series]:
    def _f(df: pd.DataFrame) -> pd.Series:
        return risk_mod.realized_vol(df["close"], n)

    return _f


def _max_dd(n: int) -> Callable[[pd.DataFrame], pd.Series]:
    def _f(df: pd.DataFrame) -> pd.Series:
        return risk_mod.max_drawdown(df["close"], n)

    return _f


DEFAULT_FACTORS: tuple[FactorSpec, ...] = (
    FactorSpec("tech_ma5", _ma(5)),
    FactorSpec("tech_ma10", _ma(10)),
    FactorSpec("tech_ma20", _ma(20)),
    FactorSpec("tech_ma60", _ma(60)),
    FactorSpec("tech_ema12", _ema(12)),
    FactorSpec("tech_ema26", _ema(26)),
    FactorSpec("tech_macd_dif", _macd_dif()),
    FactorSpec("tech_macd_hist", _macd_hist()),
    FactorSpec("tech_rsi14", _rsi(14)),
    FactorSpec("tech_atr14", _atr(14)),
    FactorSpec("tech_vol_ratio5", _vol_ratio()),
    FactorSpec("tech_new_high_20d", _new_high(20)),
    FactorSpec("risk_vol20", _vol(20), category="risk"),
    FactorSpec("risk_max_dd60", _max_dd(60), category="risk"),
)


# ---------------------------------------------------------------------------
# 计算引擎
# ---------------------------------------------------------------------------


def compute_factors(
    panel: pd.DataFrame,
    *,
    factors: Iterable[FactorSpec] = DEFAULT_FACTORS,
    as_of: date | None = None,
) -> pd.DataFrame:
    """把长面板算成截面宽表。

    Args:
        panel: 长表 ``[date, code, open, high, low, close, volume, ...]``
        factors: 要计算的因子列表
        as_of: 仅返回 ``date == as_of`` 这一截面；None 表示返回所有日期

    Returns:
        DataFrame 列：``[date, code, <factor_name>, ...]``，按 (date, code) 升序。
    """
    if panel.empty:
        return pd.DataFrame(columns=["date", "code", *(f.name for f in factors)])

    panel = panel.sort_values(["code", "date"]).reset_index(drop=True)
    factor_list = list(factors)
    out_frames = []
    for code, group in panel.groupby("code", sort=False):
        sub = group.set_index("date")
        cols: dict[str, pd.Series] = {"date": sub.index, "code": code}
        for spec in factor_list:
            try:
                cols[spec.name] = spec(sub).reset_index(drop=True)
            except Exception as exc:  # noqa: BLE001
                logger.warning("factor {} failed for {}: {}", spec.name, code, exc)
                cols[spec.name] = pd.Series([float("nan")] * len(sub))
        out = pd.DataFrame(cols)
        out_frames.append(out)
    out = pd.concat(out_frames, ignore_index=True)
    # 把 date 列统一转 datetime.date，避免 Timestamp/date 比较失败
    out["date"] = pd.to_datetime(out["date"]).dt.date
    if as_of is not None:
        as_of_d = as_of.date() if isinstance(as_of, datetime) else as_of
        out = out[out["date"] == as_of_d]
    return out.sort_values(["date", "code"]).reset_index(drop=True)


def factor_coverage(df: pd.DataFrame) -> pd.DataFrame:
    """返回每个因子列的非空率（用于覆盖率报告）。"""
    factor_cols = [c for c in df.columns if c not in {"date", "code"}]
    return pd.DataFrame(
        {
            "factor": factor_cols,
            "coverage": [df[c].notna().mean() for c in factor_cols],
            "non_null": [int(df[c].notna().sum()) for c in factor_cols],
            "total": [len(df)] * len(factor_cols),
        }
    )


__all__ = [
    "DEFAULT_FACTORS",
    "FactorSpec",
    "compute_factors",
    "factor_coverage",
]
