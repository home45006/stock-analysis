"""自选股监控页（占位实现）。"""

from __future__ import annotations

from pathlib import Path

import streamlit as st  # type: ignore[import-not-found]
import yaml

st.set_page_config(page_title="自选股监控", page_icon="⭐", layout="wide")
st.title("⭐ 自选股监控")

watchlist_path = Path("config/watchlist.yaml")
if not watchlist_path.exists():
    st.info("config/watchlist.yaml 未配置；按 docs/07_ops/CONFIG_REFERENCE.md 创建。")
else:
    data = yaml.safe_load(watchlist_path.read_text(encoding="utf-8")) or {}
    holdings = data.get("holdings", [])
    if not holdings:
        st.info("自选股清单为空")
    else:
        st.dataframe(holdings, use_container_width=True)
