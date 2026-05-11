"""选股结果页。

- 今日 Top-N 表格
- 行业分布饼图
- 选中股票 → 显示 K 线 + 因子雷达 + 信号原文
"""

from __future__ import annotations

from datetime import date, timedelta

import pandas as pd
import streamlit as st  # type: ignore[import-not-found]

from apps._charts import candlestick, factor_radar, industry_pie
from apps._data_access import (
    attach_names,
    code_label,
    code_name_map,
    demo_banner,
    demo_kline,
    demo_signals,
    is_demo_mode,
    load_basic,
    load_factors,
    load_kline,
    load_signals,
)

st.set_page_config(page_title="选股结果", page_icon="🎯", layout="wide")
st.title("🎯 今日 Top 关注")
demo_banner()

target = st.date_input("截面日期", value=date.today() - timedelta(days=1))

signals_df = load_signals(target)
if signals_df.empty:
    st.info(f"未找到 {target} 的真实信号，使用演示数据。")
    signals_df = demo_signals(target)

# 上方 metric
cols = st.columns(4)
cols[0].metric("入选数量", len(signals_df))
cols[1].metric("最高分", f"{signals_df['score'].max():.1f}" if not signals_df.empty else "—")
cols[2].metric("平均分", f"{signals_df['score'].mean():.1f}" if not signals_df.empty else "—")
cols[3].metric("中位数", f"{signals_df['score'].median():.1f}" if not signals_df.empty else "—")

# 行业分布（如果信号里没有 industry，用 stock_basic merge）
basic = load_basic()
if "industry" not in signals_df.columns and not basic.empty and "industry_l1" in basic.columns:
    signals_df = signals_df.merge(
        basic[["code", "industry_l1"]].rename(columns={"industry_l1": "industry"}),
        on="code",
        how="left",
    )

# 主体：左表格右饼图
colL, colR = st.columns([2, 1])
with colL:
    st.markdown("### Top 关注列表")
    df = signals_df.sort_values("score", ascending=False).reset_index(drop=True)
    df = attach_names(df)
    df.insert(0, "排名", range(1, len(df) + 1))
    cols_to_show = [
        c
        for c in ["排名", "code", "name", "score", "strategy", "industry", "reason"]
        if c in df.columns
    ]
    st.dataframe(df[cols_to_show], use_container_width=True, hide_index=True, height=500)

with colR:
    if "industry" in signals_df.columns:
        st.markdown("### 入选行业分布")
        counts = signals_df["industry"].fillna("unknown").value_counts()
        st.plotly_chart(industry_pie(counts, title=""), use_container_width=True)

# 单股钻取
st.markdown("---")
st.markdown("## 个股详情")
if signals_df.empty:
    st.info("无可钻取的股票")
    st.stop()

_name_map = code_name_map()
selected = st.selectbox(
    "选择股票",
    signals_df.sort_values("score", ascending=False)["code"].tolist(),
    format_func=lambda c: code_label(c, _name_map),
)

# K 线
end = target
start = end - timedelta(days=180)
kline = load_kline(selected, start, end) if not is_demo_mode() else pd.DataFrame()
if kline.empty:
    kline = demo_kline(selected, days=180)

st.plotly_chart(
    candlestick(kline, title=f"{code_label(selected, _name_map)} 日 K 线（最近 180 天）"),
    use_container_width=True,
)

# 信号原文 + 因子雷达
colA, colB = st.columns([1, 1])
with colA:
    st.markdown("### 信号说明")
    sig = signals_df[signals_df["code"] == selected].iloc[0]
    st.markdown(
        f"- **股票**：{code_label(sig['code'], _name_map)}\n"
        f"- **加权分数**：{sig['score']:.2f}\n"
        f"- **策略**：{sig.get('strategy', '—')}\n"
        f"- **行业**：{sig.get('industry', '—')}\n"
        f"- **触发原因**：{sig.get('reason', '—')}"
    )

with colB:
    st.markdown("### 因子雷达")
    factors = load_factors(target)
    if not factors.empty and selected in factors["code"].values:
        row = factors[factors["code"] == selected].iloc[0]
        radar_values = {}
        for col in ["tech_ma5", "tech_rsi14", "tech_macd_hist", "risk_vol20"]:
            if col in row and pd.notna(row[col]):
                # 简易归一化到 0-1
                v = float(row[col])
                if col == "tech_rsi14":
                    radar_values[col] = max(0, min(1, v / 100))
                elif col == "risk_vol20":
                    radar_values[col] = max(0, 1 - min(1, v))  # 低波动得高分
                else:
                    radar_values[col] = max(0, min(1, 0.5 + v / 4))
        st.plotly_chart(factor_radar(radar_values, title=""), use_container_width=True)
    else:
        # demo
        st.plotly_chart(
            factor_radar(
                {
                    "tech_ma5": 0.7,
                    "tech_rsi14": 0.45,
                    "tech_macd_hist": 0.65,
                    "risk_vol20": 0.55,
                    "fund_pe_pct": 0.35,
                },
                title="",
            ),
            use_container_width=True,
        )

# 加自选
if st.button("⭐ 加入自选"):
    st.success(f"已（演示）加入自选：{selected}。生产环境请编辑 `config/watchlist.yaml`")
