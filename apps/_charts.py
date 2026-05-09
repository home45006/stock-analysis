"""Plotly + Streamlit 通用图表组件。

把"重复的样式 + 一致的中文标签 + 颜色规范"集中在这里，页面里只关心数据。
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

# 配色：A股习惯——红涨绿跌
RED = "#d62728"
GREEN = "#2ca02c"
BLUE = "#1f77b4"
ORANGE = "#ff7f0e"
GRAY = "#7f7f7f"


def _empty_fig(text: str = "无数据") -> go.Figure:
    fig = go.Figure()
    fig.add_annotation(
        text=text,
        xref="paper",
        yref="paper",
        x=0.5,
        y=0.5,
        showarrow=False,
        font=dict(size=16, color=GRAY),
    )
    fig.update_layout(
        height=300,
        xaxis=dict(visible=False),
        yaxis=dict(visible=False),
        margin=dict(l=20, r=20, t=20, b=20),
    )
    return fig


# ---------------------------------------------------------------------------
# K 线
# ---------------------------------------------------------------------------


def candlestick(df: pd.DataFrame, *, title: str = "") -> go.Figure:
    """K 线 + 成交量副图。要求列：date, open, high, low, close, volume。"""
    if df.empty:
        return _empty_fig()

    df = df.sort_values("date").copy()
    df["date"] = pd.to_datetime(df["date"])
    colors = np.where(df["close"] >= df["open"], RED, GREEN)

    fig = go.Figure()
    fig.add_trace(
        go.Candlestick(
            x=df["date"],
            open=df["open"],
            high=df["high"],
            low=df["low"],
            close=df["close"],
            increasing=dict(line=dict(color=RED), fillcolor=RED),
            decreasing=dict(line=dict(color=GREEN), fillcolor=GREEN),
            name="OHLC",
            yaxis="y1",
        )
    )
    fig.add_trace(
        go.Bar(
            x=df["date"],
            y=df["volume"],
            marker=dict(color=colors, opacity=0.6),
            name="成交量",
            yaxis="y2",
        )
    )
    fig.update_layout(
        title=title,
        height=520,
        xaxis=dict(rangeslider=dict(visible=False)),
        yaxis=dict(domain=[0.3, 1.0], title="价格"),
        yaxis2=dict(domain=[0.0, 0.25], title="量", showticklabels=False),
        showlegend=False,
        margin=dict(l=20, r=20, t=40, b=20),
    )
    return fig


# ---------------------------------------------------------------------------
# 净值曲线
# ---------------------------------------------------------------------------


def equity_curve(
    equity: pd.Series,
    *,
    benchmark: pd.Series | None = None,
    title: str = "净值曲线",
) -> go.Figure:
    if equity.empty:
        return _empty_fig()
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=equity.index,
            y=equity.values,
            mode="lines",
            name="策略",
            line=dict(color=RED, width=2),
        )
    )
    if benchmark is not None and not benchmark.empty:
        fig.add_trace(
            go.Scatter(
                x=benchmark.index,
                y=benchmark.values,
                mode="lines",
                name="基准",
                line=dict(color=GRAY, dash="dash"),
            )
        )
    fig.update_layout(
        title=title,
        height=380,
        hovermode="x unified",
        margin=dict(l=20, r=20, t=40, b=20),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
    )
    return fig


def drawdown_area(equity: pd.Series, *, title: str = "回撤") -> go.Figure:
    if equity.empty:
        return _empty_fig()
    dd = equity / equity.cummax() - 1
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=dd.index,
            y=dd.values,
            mode="lines",
            line=dict(color=GREEN, width=1.5),
            fill="tozeroy",
            fillcolor="rgba(44, 160, 44, 0.25)",
            name="回撤",
        )
    )
    fig.update_layout(
        title=title,
        height=260,
        yaxis=dict(tickformat=".1%"),
        margin=dict(l=20, r=20, t=40, b=20),
    )
    return fig


def monthly_returns_heatmap(equity: pd.Series, *, title: str = "月度收益") -> go.Figure:
    """把日净值转成"年-月"二维热力图。"""
    if equity.empty:
        return _empty_fig()
    eq = equity.copy()
    eq.index = pd.to_datetime(eq.index)
    monthly = eq.resample("ME").last().pct_change().dropna()
    df = pd.DataFrame({"ret": monthly.values, "ym": monthly.index})
    df["year"] = df["ym"].dt.year
    df["month"] = df["ym"].dt.month
    pivot = df.pivot_table(index="year", columns="month", values="ret", aggfunc="first")
    if pivot.empty:
        return _empty_fig("数据不足")

    fig = go.Figure(
        data=go.Heatmap(
            z=pivot.values * 100,
            x=[f"{m}月" for m in pivot.columns],
            y=pivot.index,
            colorscale=[[0, GREEN], [0.5, "white"], [1, RED]],
            zmid=0,
            text=[[f"{v:+.1f}%" if pd.notna(v) else "" for v in row] for row in pivot.values * 100],
            texttemplate="%{text}",
            textfont=dict(size=10),
            colorbar=dict(title="%"),
        )
    )
    fig.update_layout(
        title=title,
        height=max(220, 60 + 40 * len(pivot.index)),
        yaxis=dict(autorange="reversed"),
        margin=dict(l=20, r=20, t=40, b=20),
    )
    return fig


# ---------------------------------------------------------------------------
# 行业 / 分布
# ---------------------------------------------------------------------------


def industry_pie(counts: pd.Series, *, title: str = "行业分布", hole: float = 0.4) -> go.Figure:
    if counts.empty:
        return _empty_fig()
    fig = go.Figure(
        go.Pie(
            labels=counts.index.astype(str),
            values=counts.values,
            hole=hole,
            textinfo="label+percent",
        )
    )
    fig.update_layout(title=title, height=380, margin=dict(l=20, r=20, t=40, b=20))
    return fig


def industry_heatmap(df: pd.DataFrame, *, title: str = "行业涨跌") -> go.Figure:
    """要求列：industry, change_pct。"""
    if df.empty:
        return _empty_fig()
    df = df.sort_values("change_pct", ascending=False).head(28)
    fig = go.Figure(
        go.Bar(
            x=df["change_pct"] * 100,
            y=df["industry"],
            orientation="h",
            marker=dict(
                color=[RED if v >= 0 else GREEN for v in df["change_pct"]],
            ),
            text=[f"{v * 100:+.2f}%" for v in df["change_pct"]],
            textposition="auto",
        )
    )
    fig.update_layout(
        title=title,
        height=max(280, 24 * len(df)),
        xaxis=dict(title="涨跌幅 (%)", zeroline=True, zerolinecolor=GRAY),
        yaxis=dict(autorange="reversed"),
        margin=dict(l=20, r=20, t=40, b=20),
    )
    return fig


# ---------------------------------------------------------------------------
# 因子雷达 / 分布
# ---------------------------------------------------------------------------


def factor_radar(values: dict[str, float], *, title: str = "") -> go.Figure:
    if not values:
        return _empty_fig()
    cats = list(values.keys())
    vals = list(values.values())
    cats.append(cats[0])
    vals.append(vals[0])
    fig = go.Figure()
    fig.add_trace(
        go.Scatterpolar(
            r=vals,
            theta=cats,
            fill="toself",
            line=dict(color=BLUE),
            fillcolor="rgba(31, 119, 180, 0.3)",
        )
    )
    fig.update_layout(
        title=title,
        height=380,
        polar=dict(radialaxis=dict(visible=True, range=[0, 1])),
        showlegend=False,
        margin=dict(l=40, r=40, t=40, b=40),
    )
    return fig


def histogram(values: pd.Series, *, title: str = "", bins: int = 40) -> go.Figure:
    if values.empty:
        return _empty_fig()
    fig = go.Figure(
        go.Histogram(x=values.dropna(), nbinsx=bins, marker=dict(color=BLUE, opacity=0.7))
    )
    fig.update_layout(
        title=title,
        height=320,
        margin=dict(l=20, r=20, t=40, b=20),
        bargap=0.05,
    )
    return fig


# ---------------------------------------------------------------------------
# 时序通用
# ---------------------------------------------------------------------------


def timeseries(
    df: pd.DataFrame,
    *,
    x: str = "date",
    y: str | list[str],
    title: str = "",
    height: int = 320,
) -> go.Figure:
    if df.empty:
        return _empty_fig()
    cols = [y] if isinstance(y, str) else list(y)
    fig = px.line(df, x=x, y=cols)
    fig.update_layout(
        title=title,
        height=height,
        hovermode="x unified",
        margin=dict(l=20, r=20, t=40, b=20),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
    )
    return fig


def grouped_curves(curves: dict[str, pd.Series], *, title: str = "") -> go.Figure:
    """同一图上叠加多条净值线，用于因子分组回测。"""
    if not curves:
        return _empty_fig()
    fig = go.Figure()
    for name, series in curves.items():
        fig.add_trace(
            go.Scatter(x=series.index, y=series.values, mode="lines", name=name)
        )
    fig.update_layout(
        title=title,
        height=380,
        hovermode="x unified",
        margin=dict(l=20, r=20, t=40, b=20),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
    )
    return fig


__all__ = [
    "BLUE",
    "GRAY",
    "GREEN",
    "ORANGE",
    "RED",
    "candlestick",
    "drawdown_area",
    "equity_curve",
    "factor_radar",
    "grouped_curves",
    "histogram",
    "industry_heatmap",
    "industry_pie",
    "monthly_returns_heatmap",
    "timeseries",
]
