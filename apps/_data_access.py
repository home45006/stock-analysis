"""Streamlit 页面共享的"数据兜底"工具。

设计原则：

- 真实数据存在则读真实数据；不存在则给出"演示数据"，让 Dashboard 即便在新项目里
  没初始化前也有可视化效果（页面顶部会显式提示 demo 模式）。
- 所有 IO 都做 `@st.cache_data` 缓存，加载多次同日数据不重复读盘。
"""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import streamlit as st

from src.settings import get_settings

# ---------------------------------------------------------------------------
# 真实数据
# ---------------------------------------------------------------------------


@st.cache_data(ttl=300)
def load_basic() -> pd.DataFrame:
    path = get_settings().data.processed / "stock_basic.parquet"
    if not path.exists():
        return pd.DataFrame()
    return pd.read_parquet(path)


@st.cache_data(ttl=300)
def code_name_map() -> dict[str, str]:
    """code → 中文名 字典；缺数据时返回空。"""
    basic = load_basic()
    if basic.empty or "name" not in basic.columns:
        return {}
    return dict(zip(basic["code"].astype(str), basic["name"].astype(str), strict=False))


def code_label(code: str, mapping: dict[str, str] | None = None) -> str:
    """渲染成 ``000001 平安银行``；无名称时只显示 code。"""
    m = mapping if mapping is not None else code_name_map()
    name = m.get(str(code), "")
    return f"{code} {name}" if name else str(code)


def attach_names(df: pd.DataFrame, code_col: str = "code") -> pd.DataFrame:
    """在 ``code`` 列后插入 ``name`` 列。已有 ``name`` 时填补空值。"""
    if df.empty or code_col not in df.columns:
        return df
    m = code_name_map()
    out = df.copy()
    names = out[code_col].astype(str).map(m).fillna("")
    if "name" in out.columns:
        out["name"] = out["name"].astype(str).where(out["name"].astype(str) != "", names)
    else:
        idx = list(out.columns).index(code_col) + 1
        out.insert(idx, "name", names)
    return out


@st.cache_data(ttl=300)
def load_calendar() -> pd.DataFrame:
    path = get_settings().data.processed / "calendar.parquet"
    if not path.exists():
        return pd.DataFrame()
    return pd.read_parquet(path)


@st.cache_data(ttl=120)
def load_kline(code: str, start: date, end: date) -> pd.DataFrame:
    """单只股票日线（用 Loader 读 DuckDB）。"""
    from src.data.loader import Loader

    loader = Loader()
    df = loader.get_kline([code], start, end)
    return df


@st.cache_data(ttl=120)
def load_signals(as_of: date) -> pd.DataFrame:
    path = get_settings().data.processed / "signals" / f"date={as_of}" / "data.parquet"
    if not path.exists():
        return pd.DataFrame()
    return pd.read_parquet(path)


@st.cache_data(ttl=120)
def load_factors(as_of: date) -> pd.DataFrame:
    path = get_settings().data.processed / "factors_daily" / f"date={as_of}" / "data.parquet"
    if not path.exists():
        return pd.DataFrame()
    return pd.read_parquet(path)


@st.cache_data(ttl=300)
def load_meta() -> dict:
    path = get_settings().data.meta / "last_update.json"
    if not path.exists():
        return {}
    import json

    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}


def list_backtest_runs() -> list[Path]:
    root = get_settings().data.root_path / "backtest" / "runs"
    if not root.exists():
        return []
    return sorted(
        [p for p in root.iterdir() if p.is_dir() and (p / "config.json").exists()],
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )


# ---------------------------------------------------------------------------
# 演示数据（demo mode）
# ---------------------------------------------------------------------------


def _seeded_rng(key: str) -> np.random.Generator:
    return np.random.default_rng(abs(hash(key)) % (2**31))


def demo_kline(code: str = "600519", days: int = 250) -> pd.DataFrame:
    rng = _seeded_rng(f"kline:{code}:{days}")
    base = date.today() - timedelta(days=days)
    rows = []
    price = 1500.0
    for i in range(days):
        d = base + timedelta(days=i)
        if d.weekday() >= 5:
            continue
        ret = rng.normal(0.0008, 0.018)
        price *= 1 + ret
        high = price * (1 + abs(rng.normal(0, 0.01)))
        low = price * (1 - abs(rng.normal(0, 0.01)))
        open_ = price * (1 + rng.normal(0, 0.004))
        rows.append(
            {
                "date": d,
                "code": code,
                "open": open_,
                "high": max(high, price, open_),
                "low": min(low, price, open_),
                "close": price,
                "volume": int(800_000 + rng.integers(0, 600_000)),
                "amount": price * 1_000_000,
                "turnover": float(rng.uniform(0.005, 0.03)),
                "pct_change": ret,
                "is_trading": 1,
            }
        )
    return pd.DataFrame(rows)


def demo_signals(as_of: date) -> pd.DataFrame:
    rng = _seeded_rng(f"sig:{as_of.isoformat()}")
    industries = [
        "食品饮料",
        "电子",
        "新能源",
        "医药生物",
        "金融",
        "汽车",
        "计算机",
        "机械",
    ]
    rows = []
    # 优先使用真实 stock_basic 的代码池，找不到时再退化到随机 6 位代码
    basic = load_basic()
    real_codes = basic["code"].astype(str).tolist() if not basic.empty else []
    if real_codes:
        # 用 numpy Generator.choice 取 20 个不重复
        size = min(20, len(real_codes))
        pool = list(rng.choice(real_codes, size=size, replace=False))
    else:
        pool = [f"{rng.integers(60, 69)}{rng.integers(1000, 9999):04d}" for _ in range(20)]
    for i, code in enumerate(pool):
        rows.append(
            {
                "date": as_of,
                "code": code,
                "strategy": "ensemble",
                "action": "buy",
                "score": float(95 - i * 1.8 + rng.normal(0, 1.5)),
                "reason": rng.choice(
                    [
                        "MA5 上穿 MA20，量比 1.8",
                        "MACD 金叉，柱由负转正",
                        "RSI 超卖反弹，回撤 -12%",
                        f"行业 [{rng.choice(industries)}] 动量 +8.5%",
                    ]
                ),
                "industry": rng.choice(industries),
            }
        )
    return pd.DataFrame(rows)


def demo_index_curve(name: str = "沪深300", days: int = 250) -> pd.DataFrame:
    rng = _seeded_rng(f"idx:{name}")
    base = date.today() - timedelta(days=days)
    rows = []
    val = 4000.0
    for i in range(days):
        d = base + timedelta(days=i)
        if d.weekday() >= 5:
            continue
        val *= 1 + rng.normal(0.0005, 0.012)
        rows.append({"date": d, "name": name, "value": val})
    return pd.DataFrame(rows)


def demo_industry_perf() -> pd.DataFrame:
    rng = _seeded_rng("ind_perf")
    industries = [
        "食品饮料",
        "电子",
        "新能源",
        "医药生物",
        "金融",
        "汽车",
        "计算机",
        "机械",
        "化工",
        "钢铁",
        "煤炭",
        "建材",
        "交通运输",
        "家电",
        "纺织服装",
        "传媒",
    ]
    return pd.DataFrame(
        {
            "industry": industries,
            "change_pct": rng.normal(0.005, 0.025, size=len(industries)),
        }
    )


def demo_north_money(days: int = 60) -> pd.DataFrame:
    rng = _seeded_rng("north")
    base = date.today() - timedelta(days=days)
    rows = []
    flow = 0
    for i in range(days):
        d = base + timedelta(days=i)
        if d.weekday() >= 5:
            continue
        flow += float(rng.normal(50, 200))  # 亿元
        rows.append({"date": d, "net_flow_yi": flow})
    return pd.DataFrame(rows)


def demo_factor_panel(n_stocks: int = 200) -> pd.DataFrame:
    rng = _seeded_rng(f"factor:{n_stocks}")
    return pd.DataFrame(
        {
            "code": [f"{rng.integers(1, 7)}{rng.integers(0, 999999):06d}" for _ in range(n_stocks)],
            "tech_ma5": rng.normal(0, 1, n_stocks),
            "tech_rsi14": rng.uniform(20, 80, n_stocks),
            "tech_macd_hist": rng.normal(0, 0.5, n_stocks),
            "risk_vol20": rng.uniform(0.1, 0.5, n_stocks),
            "risk_max_dd60": -np.abs(rng.normal(0.1, 0.05, n_stocks)),
        }
    )


def demo_ic_series(days: int = 120) -> pd.DataFrame:
    rng = _seeded_rng(f"ic:{days}")
    base = date.today() - timedelta(days=days)
    rows = []
    for i in range(days):
        d = base + timedelta(days=i)
        if d.weekday() >= 5:
            continue
        rows.append(
            {
                "date": d,
                "tech_ma5_ma20_ratio": float(rng.normal(0.04, 0.08)),
                "tech_rsi14": float(rng.normal(0.02, 0.07)),
                "fund_pe_pct_ind": float(rng.normal(-0.01, 0.06)),
            }
        )
    return pd.DataFrame(rows)


def demo_quintile_curves(days: int = 120) -> dict[str, pd.Series]:
    rng = _seeded_rng(f"quint:{days}")
    base = pd.bdate_range(end=date.today(), periods=days)
    out: dict[str, pd.Series] = {}
    for q, mu in [("Q1（最低）", -0.0006), ("Q2", -0.0002), ("Q3", 0.0001), ("Q4", 0.0005), ("Q5（最高）", 0.0012)]:
        ret = rng.normal(mu, 0.012, days)
        out[q] = pd.Series(np.cumprod(1 + ret), index=base)
    return out


def is_demo_mode() -> bool:
    """看 stock_basic + signals 是否为空——若全空，进入 demo 模式。"""
    return load_basic().empty


def demo_banner() -> None:
    if is_demo_mode():
        st.warning(
            "🟡 **演示模式**：当前 `data/processed/` 为空，下方所有图表使用合成数据。"
            "请运行 `uv run stock-cli init --since 2020-01-01` 后查看真实数据。"
        )


__all__ = [
    "attach_names",
    "code_label",
    "code_name_map",
    "demo_banner",
    "demo_factor_panel",
    "demo_ic_series",
    "demo_index_curve",
    "demo_industry_perf",
    "demo_kline",
    "demo_north_money",
    "demo_quintile_curves",
    "demo_signals",
    "is_demo_mode",
    "list_backtest_runs",
    "load_basic",
    "load_calendar",
    "load_factors",
    "load_kline",
    "load_meta",
    "load_signals",
]
