"""AI 板块专项分析。

聚焦 HS300 中 6 个 AI 强相关子行业（半导体 / 元器件 / 通信设备 / IT 设备 /
软件服务 / 互联网），提供：

- 顶部 metric：成分股数、近 20 日板块涨幅、跑赢 HS300 比例、强势龙头数
- 子行业表现：5 / 20 / 60 日累计涨幅条形图
- 板块等权净值 vs HS300（最近 1 年）
- 个股 ranking 表：code / 名称 / 子行业 / 多周期涨幅 / 当前价
- 龙头 K 线钻取
"""

from __future__ import annotations

from datetime import date, timedelta

import pandas as pd
import plotly.graph_objects as go  # type: ignore[import-not-found]
import streamlit as st  # type: ignore[import-not-found]

from apps._charts import GREEN, RED, candlestick, timeseries
from apps._data_access import (
    attach_names,
    code_label,
    code_name_map,
    load_basic,
    load_kline,
)
from src.data.loader import Loader

st.set_page_config(page_title="AI 板块", page_icon="🤖", layout="wide")
st.title("🤖 AI 板块专项分析")
st.caption("HS300 内 AI 相关子行业聚合视图（半导体 / 元器件 / 通信设备 / IT 设备 / 软件服务 / 互联网）")

# ---------------------------------------------------------------------------
# AI 板块定义
# ---------------------------------------------------------------------------
AI_SUB_INDUSTRIES = ["半导体", "元器件", "通信设备", "IT设备", "软件服务", "互联网"]


@st.cache_data(ttl=300)
def _ai_universe() -> pd.DataFrame:
    basic = load_basic()
    if basic.empty or "industry_l1" not in basic.columns:
        return pd.DataFrame()
    df = basic[basic["industry_l1"].isin(AI_SUB_INDUSTRIES)].copy()
    df = df[["code", "name", "industry_l1"]].rename(columns={"industry_l1": "子行业"})
    return df.reset_index(drop=True)


@st.cache_data(ttl=300)
def _load_panel(codes: tuple[str, ...], start: date, end: date) -> pd.DataFrame:
    if not codes:
        return pd.DataFrame()
    loader = Loader()
    df = loader.get_kline(list(codes), start, end)
    if df.empty:
        return df
    df["date"] = pd.to_datetime(df["date"]).dt.date
    return df.sort_values(["code", "date"]).reset_index(drop=True)


@st.cache_data(ttl=300)
def _benchmark_curve(start: date, end: date) -> pd.Series:
    """HS300 等权基准（用 stock_basic 全市场而不是只 AI）。"""
    basic = load_basic()
    if basic.empty:
        return pd.Series(dtype=float)
    loader = Loader()
    df = loader.get_kline(basic["code"].astype(str).tolist(), start, end)
    if df.empty:
        return pd.Series(dtype=float)
    df["date"] = pd.to_datetime(df["date"]).dt.date
    pivot = df.pivot_table(index="date", columns="code", values="close").sort_index()
    daily_ret = pivot.pct_change().mean(axis=1)
    return (1 + daily_ret.fillna(0)).cumprod().rename("HS300 等权")


# ---------------------------------------------------------------------------
# 主体
# ---------------------------------------------------------------------------
universe = _ai_universe()
if universe.empty:
    st.error("未找到 AI 板块成分股；先跑 `scripts/refresh_stock_basic.py` 补 industry_l1。")
    st.stop()

end = st.date_input("基准截面日", value=date(2026, 5, 8))
lookback = st.selectbox("回看区间", options=[60, 120, 250], index=1, format_func=lambda d: f"{d} 个交易日")
start = end - timedelta(days=int(lookback * 1.6))  # 留足日历日 → 交易日

panel = _load_panel(tuple(universe["code"]), start, end)
if panel.empty:
    st.warning(f"区间 [{start}, {end}] 无 AI 板块 K 线数据")
    st.stop()

# 透视 close → 计算各周期收益
pivot = panel.pivot_table(index="date", columns="code", values="close").sort_index()
last_close = pivot.iloc[-1]


def _period_return(df: pd.DataFrame, n: int) -> pd.Series:
    if len(df) <= n:
        return pd.Series(index=df.columns, dtype=float)
    return df.iloc[-1] / df.iloc[-1 - n] - 1


ret_1d = _period_return(pivot, 1)
ret_5d = _period_return(pivot, 5)
ret_20d = _period_return(pivot, 20)
ret_60d = _period_return(pivot, min(60, len(pivot) - 1))

# 顶部 metric
sector_eq = pivot.pct_change().mean(axis=1).add(1).cumprod()
sector_20d = float(sector_eq.iloc[-1] / sector_eq.iloc[-min(21, len(sector_eq))] - 1) if len(sector_eq) > 21 else 0.0
benchmark = _benchmark_curve(start, end)
bench_20d = (
    float(benchmark.iloc[-1] / benchmark.iloc[-min(21, len(benchmark))] - 1)
    if len(benchmark) > 21
    else 0.0
)
win_count = int((ret_20d > bench_20d).sum())
hot_count = int((ret_20d > 0.10).sum())

cols = st.columns(4)
cols[0].metric("AI 板块成分", f"{len(universe)} 只", f"{universe['子行业'].nunique()} 子行业")
cols[1].metric(
    "板块近 20 日",
    f"{sector_20d:+.2%}",
    delta=f"vs HS300 {sector_20d - bench_20d:+.2%}",
    delta_color="inverse",
)
cols[2].metric("跑赢 HS300 个数", f"{win_count} / {len(universe)}")
cols[3].metric("近 20 日涨幅 > 10%", f"{hot_count} 只")

st.markdown("---")

# ---------------------------------------------------------------------------
# 子行业表现
# ---------------------------------------------------------------------------
st.markdown("## 子行业表现")

sub_table = []
for sub, grp in universe.groupby("子行业"):
    codes_in = [c for c in grp["code"] if c in pivot.columns]
    if not codes_in:
        continue
    sub_pivot = pivot[codes_in]
    sub_eq = sub_pivot.pct_change().mean(axis=1).add(1).cumprod()

    def _eq_ret(n: int) -> float:
        if len(sub_eq) <= n:
            return float("nan")
        return float(sub_eq.iloc[-1] / sub_eq.iloc[-1 - n] - 1)

    sub_table.append(
        {
            "子行业": sub,
            "成分数": len(codes_in),
            "5 日": _eq_ret(5),
            "20 日": _eq_ret(20),
            "60 日": _eq_ret(min(60, len(sub_eq) - 1)),
        }
    )
sub_df = pd.DataFrame(sub_table).sort_values("20 日", ascending=False)

colL, colR = st.columns([2, 1])
with colL:
    fig = go.Figure()
    for period, color in [("5 日", "#a0a0a0"), ("20 日", RED), ("60 日", "#9467bd")]:
        fig.add_trace(
            go.Bar(
                name=period,
                x=sub_df["子行业"],
                y=sub_df[period] * 100,
                text=[f"{v:+.1%}" if pd.notna(v) else "—" for v in sub_df[period]],
                textposition="outside",
            )
        )
    fig.update_layout(
        barmode="group",
        yaxis_title="累计涨幅 (%)",
        height=400,
        margin=dict(l=20, r=20, t=40, b=20),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
    )
    st.plotly_chart(fig, use_container_width=True)

with colR:
    styled = sub_df.style.format({"5 日": "{:+.2%}", "20 日": "{:+.2%}", "60 日": "{:+.2%}"})
    styled = styled.map(
        lambda v: f"color: {RED}" if isinstance(v, (int, float)) and v > 0 else f"color: {GREEN}",
        subset=["5 日", "20 日", "60 日"],
    )
    st.dataframe(styled, use_container_width=True, hide_index=True, height=300)

# ---------------------------------------------------------------------------
# 板块净值 vs 大盘
# ---------------------------------------------------------------------------
st.markdown("## AI 板块等权净值 vs HS300")
curves_df = pd.DataFrame(
    {
        "date": sector_eq.index,
        "AI 板块等权": (sector_eq / sector_eq.iloc[0]).values,
    }
)
if not benchmark.empty:
    bench_aligned = benchmark.reindex(sector_eq.index).ffill()
    curves_df["HS300 等权"] = (bench_aligned / bench_aligned.iloc[0]).values
st.plotly_chart(
    timeseries(curves_df, x="date", y=[c for c in curves_df.columns if c != "date"], title=f"首日={start} 归一化", height=380),
    use_container_width=True,
)

# ---------------------------------------------------------------------------
# 个股 ranking
# ---------------------------------------------------------------------------
st.markdown("## 个股 Ranking")

rank_df = universe.copy()
rank_df["现价"] = rank_df["code"].map(last_close).astype(float)
rank_df["1 日"] = rank_df["code"].map(ret_1d).astype(float)
rank_df["5 日"] = rank_df["code"].map(ret_5d).astype(float)
rank_df["20 日"] = rank_df["code"].map(ret_20d).astype(float)
rank_df["60 日"] = rank_df["code"].map(ret_60d).astype(float)

sub_filter = st.multiselect(
    "子行业过滤",
    options=sorted(universe["子行业"].unique()),
    default=sorted(universe["子行业"].unique()),
)
sort_by = st.selectbox("排序依据", ["20 日", "60 日", "5 日", "1 日"], index=0)
view = rank_df[rank_df["子行业"].isin(sub_filter)].copy()
view = view.sort_values(sort_by, ascending=False).reset_index(drop=True)
view.insert(0, "排名", range(1, len(view) + 1))

styled = view.style.format(
    {"现价": "{:.2f}", "1 日": "{:+.2%}", "5 日": "{:+.2%}", "20 日": "{:+.2%}", "60 日": "{:+.2%}"}
).map(
    lambda v: f"color: {RED}" if isinstance(v, (int, float)) and v > 0 else f"color: {GREEN}",
    subset=["1 日", "5 日", "20 日", "60 日"],
)
st.dataframe(styled, use_container_width=True, hide_index=True, height=400)

# ---------------------------------------------------------------------------
# K 线钻取
# ---------------------------------------------------------------------------
st.markdown("## K 线钻取")
name_map = code_name_map()
choices = view["code"].tolist()
sel = st.selectbox("选择股票", choices, format_func=lambda c: code_label(c, name_map))

kl = load_kline(sel, end - timedelta(days=int(lookback * 1.6)), end)
if kl.empty:
    st.info("无 K 线数据")
else:
    st.plotly_chart(
        candlestick(kl, title=f"{code_label(sel, name_map)} 日 K"),
        use_container_width=True,
    )
    # 个股 metric 列
    last = kl.sort_values("date").iloc[-1]
    sub_industry = universe[universe["code"] == sel]["子行业"].iloc[0]
    cols2 = st.columns(4)
    cols2[0].metric("子行业", sub_industry)
    cols2[1].metric("现价", f"{last['close']:.2f}")
    cols2[2].metric("最新涨跌", f"{last.get('pct_change', 0):+.2%}")
    cols2[3].metric("成交额", f"{last.get('amount', 0) / 1e8:.2f} 亿")
