"""Streamlit 主入口。

跑法：

    uv run streamlit run apps/dashboard.py

页面在 ``apps/pages/`` 下；本文件仅渲染欢迎页 + 系统状态。
"""

from __future__ import annotations

import streamlit as st  # type: ignore[import-not-found]

from src import __version__
from src.settings import get_settings


def main() -> None:
    st.set_page_config(page_title="stock-analysis", page_icon="📈", layout="wide")
    st.title("📈 stock-analysis")
    st.caption(f"v{__version__} · A股个人量化投研系统")

    settings = get_settings()
    cols = st.columns(3)
    cols[0].metric("数据根目录", str(settings.data.root_path))
    cols[1].metric("时区", settings.locale.timezone)
    cols[2].metric("基准", settings.backtest.benchmark)

    st.markdown("## 快速导航")
    st.markdown(
        "- **市场概览**：今日指数、行业涨跌、北向资金\n"
        "- **选股结果**：今日 Top 20 关注列表\n"
        "- **自选股监控**：持仓快照与异常告警\n"
        "- **策略回测**：交互式跑回测"
    )

    st.markdown("## 系统状态")
    last_update = settings.data.meta / "last_update.json"
    if last_update.exists():
        st.json(last_update.read_text(encoding="utf-8"))
    else:
        st.warning("尚未初始化数据，跑 `stock-cli init --since YYYY-MM-DD`")


if __name__ == "__main__":
    main()
