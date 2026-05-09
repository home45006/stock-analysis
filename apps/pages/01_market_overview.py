"""市场概览页。

展示：
- 指数走势（演示）
- 全市场行业涨跌排名
- 北向资金
- 已收录股票分布
"""

from __future__ import annotations

import streamlit as st  # type: ignore[import-not-found]

from apps._charts import (
    industry_heatmap,
    industry_pie,
    timeseries,
)
from apps._data_access import (
    demo_banner,
    demo_index_curve,
    demo_industry_perf,
    demo_north_money,
    load_basic,
    load_calendar,
)

st.set_page_config(page_title="市场概览", page_icon="📊", layout="wide")
st.title("📊 市场概览")
demo_banner()

basic = load_basic()
cal = load_calendar()

# 顶部 metric
cols = st.columns(4)
cols[0].metric("已收录股票数", len(basic) if not basic.empty else "—")
cols[1].metric("交易日（已收录）", len(cal[cal.get("is_open", 1) == 1]) if not cal.empty else "—")
if not basic.empty and "industry_l1" in basic.columns:
    cols[2].metric("覆盖行业数", basic["industry_l1"].nunique())
else:
    cols[2].metric("覆盖行业数", "—")
cols[3].metric("演示模式", "是" if basic.empty else "否")

# 指数走势
st.markdown("## 指数走势")
idx_choice = st.multiselect(
    "选择指数",
    ["沪深300", "上证50", "中证500", "创业板指"],
    default=["沪深300", "中证500"],
)
if idx_choice:
    import pandas as pd

    parts = [demo_index_curve(name, 250) for name in idx_choice]
    df = pd.concat(parts, ignore_index=True)
    pivot = df.pivot_table(index="date", columns="name", values="value")
    pivot = pivot / pivot.iloc[0]  # 归一化
    pivot = pivot.reset_index()
    st.plotly_chart(
        timeseries(pivot, x="date", y=idx_choice, title="归一化指数走势（演示数据）", height=400),
        use_container_width=True,
    )

# 行业涨跌
colA, colB = st.columns([2, 1])
with colA:
    st.markdown("## 行业涨跌（今日）")
    st.plotly_chart(industry_heatmap(demo_industry_perf(), title=""), use_container_width=True)

with colB:
    st.markdown("## 行业分布（已收录）")
    if not basic.empty and "industry_l1" in basic.columns:
        counts = basic["industry_l1"].value_counts().head(15)
    else:
        # demo
        import pandas as pd

        counts = pd.Series(
            {
                "电子": 320,
                "医药生物": 280,
                "机械设备": 230,
                "化工": 210,
                "计算机": 198,
                "电力设备": 175,
                "食品饮料": 100,
                "家用电器": 80,
                "汽车": 175,
                "传媒": 90,
            }
        )
    st.plotly_chart(industry_pie(counts, title=""), use_container_width=True)

# 北向资金
st.markdown("## 北向资金（累计净流入）")
nm = demo_north_money(120)
st.plotly_chart(
    timeseries(nm, x="date", y="net_flow_yi", title="（亿元，演示）", height=320),
    use_container_width=True,
)
