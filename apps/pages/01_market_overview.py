"""市场概览页（占位实现）。"""

from __future__ import annotations

import pandas as pd
import streamlit as st  # type: ignore[import-not-found]

from src.settings import get_settings

st.set_page_config(page_title="市场概览", page_icon="📊", layout="wide")
st.title("📊 市场概览")

paths = get_settings().data
calendar_path = paths.processed / "calendar.parquet"
basic_path = paths.processed / "stock_basic.parquet"

cols = st.columns(2)
if calendar_path.exists():
    cal = pd.read_parquet(calendar_path)
    cols[0].metric("交易日数（已记录）", len(cal[cal.get("is_open", 1) == 1]))
else:
    cols[0].info("calendar 数据未就绪")

if basic_path.exists():
    basic = pd.read_parquet(basic_path)
    cols[1].metric("已收录股票数", len(basic))
    if "industry_l1" in basic.columns:
        st.subheader("行业分布")
        st.bar_chart(basic["industry_l1"].value_counts().head(20))
else:
    cols[1].info("stock_basic 数据未就绪")
