"""因子研究页。

- 选一只因子（从 factors_daily 列）
- 当日截面分布
- IC 时序（演示）
- 分组（quintile）净值（演示）

真实场景下应当从 ``data/factor_research/`` 加载预计算的 IC 与分组结果；
这里在没有真实数据时降级为合成数据演示。
"""

from __future__ import annotations

from datetime import date, timedelta

import numpy as np
import pandas as pd
import streamlit as st  # type: ignore[import-not-found]

from apps._charts import grouped_curves, histogram, timeseries
from apps._data_access import (
    attach_names,
    demo_banner,
    demo_factor_panel,
    demo_ic_series,
    demo_quintile_curves,
    load_factors,
)

st.set_page_config(page_title="因子研究", page_icon="🔬", layout="wide")
st.title("🔬 因子研究")
demo_banner()

target = st.date_input(
    "因子截面日期",
    value=date.today() - timedelta(days=1),
    key="factor_date",
)

panel = load_factors(target)
if panel.empty:
    st.info(f"未找到 {target} 的真实因子，使用演示数据。")
    panel = demo_factor_panel(300)

factor_cols = [c for c in panel.columns if c not in {"date", "code"}]
if not factor_cols:
    st.warning("当前数据无可视化因子列")
    st.stop()

factor_choice = st.selectbox("选择因子", factor_cols)

# 顶部 metric
col1, col2, col3, col4 = st.columns(4)
series = panel[factor_choice].dropna()
col1.metric("覆盖股票数", len(series))
col2.metric("均值", f"{series.mean():.4f}")
col3.metric("标准差", f"{series.std():.4f}")
col4.metric("非空率", f"{series.notna().mean() * 100:.1f}%")


# 截面分布
st.markdown("## 因子截面分布")
st.plotly_chart(
    histogram(series, title=f"{factor_choice} 分布", bins=40),
    use_container_width=True,
)

# Top / Bottom 10
colA, colB = st.columns(2)
with colA:
    st.markdown("### Top 10 高暴露")
    top = panel.nlargest(10, factor_choice)[["code", factor_choice]].reset_index(drop=True)
    st.dataframe(attach_names(top), use_container_width=True, hide_index=True)
with colB:
    st.markdown("### Bottom 10 低暴露")
    bot = panel.nsmallest(10, factor_choice)[["code", factor_choice]].reset_index(drop=True)
    st.dataframe(attach_names(bot), use_container_width=True, hide_index=True)


# IC 时序
st.markdown("## IC 时序（演示）")
st.caption("Information Coefficient：因子与下期收益的截面相关系数；正值表明因子有预测力。")
ic_df = demo_ic_series(120)
st.plotly_chart(
    timeseries(ic_df, x="date", y=list(ic_df.columns.drop("date")), title="多因子 IC", height=320),
    use_container_width=True,
)
ic_summary = ic_df.drop(columns=["date"]).describe().T[["mean", "std"]]
ic_summary["ICIR"] = ic_summary["mean"] / ic_summary["std"].replace(0, np.nan)
st.markdown("### IC 摘要")
st.dataframe(
    ic_summary.style.format("{:.4f}"),
    use_container_width=True,
)

# 分组净值
st.markdown("## 五分位分组净值（演示）")
st.caption("把股票按因子值五等分，每组按等权构造组合；Q5（最高分位）减 Q1（最低分位）即多空收益。")
curves = demo_quintile_curves(120)
st.plotly_chart(grouped_curves(curves, title=""), use_container_width=True)

# 多空净值
ls = curves["Q5（最高）"] / curves["Q1（最低）"]
st.markdown("### 多空净值（Q5 - Q1）")
ls_df = pd.DataFrame({"date": ls.index, "long_short": ls.values})
st.plotly_chart(timeseries(ls_df, x="date", y="long_short", height=260), use_container_width=True)
