"""选股结果页：展示当日 Top-N 关注列表。"""

from __future__ import annotations

from datetime import date, timedelta

import pandas as pd
import streamlit as st  # type: ignore[import-not-found]

from src.settings import get_settings

st.set_page_config(page_title="选股结果", page_icon="🎯", layout="wide")
st.title("🎯 今日 Top 关注")

paths = get_settings().data

target = st.date_input("截面日期", value=date.today() - timedelta(days=1))
signals_path = paths.processed / "signals" / f"date={target}" / "data.parquet"

if not signals_path.exists():
    st.warning(f"未找到 {target} 的信号；先跑 `stock-cli signal --date {target}`")
else:
    df = pd.read_parquet(signals_path).sort_values("score", ascending=False)
    st.metric("入选数量", len(df))
    st.dataframe(
        df[["code", "score", "strategy", "reason"]].reset_index(drop=True),
        use_container_width=True,
    )
