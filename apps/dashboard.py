"""Streamlit 主入口。

跑法：

    uv run streamlit run apps/dashboard.py

页面在 ``apps/pages/`` 下；本文件渲染欢迎页 + 系统状态总览。
"""

from __future__ import annotations

import streamlit as st  # type: ignore[import-not-found]

from apps._charts import industry_heatmap, timeseries
from apps._data_access import (
    demo_banner,
    demo_index_curve,
    demo_industry_perf,
    demo_north_money,
    list_backtest_runs,
    load_meta,
)
from src import __version__
from src.settings import get_settings


def main() -> None:
    st.set_page_config(page_title="stock-analysis", page_icon="📈", layout="wide")
    st.title("📈 stock-analysis")
    st.caption(f"v{__version__} · A股个人量化投研系统")

    demo_banner()

    settings = get_settings()
    cols = st.columns(4)
    cols[0].metric("数据根目录", str(settings.data.root_path))
    cols[1].metric("时区", settings.locale.timezone)
    cols[2].metric("基准", settings.backtest.benchmark)
    runs = list_backtest_runs()
    cols[3].metric("回测记录数", len(runs))

    # 顶部：指数走势 + 行业涨跌（demo or 真实）
    st.markdown("## 今日市场速览")
    colA, colB = st.columns([2, 1])
    with colA:
        idx_df = demo_index_curve(days=180)
        st.plotly_chart(
            timeseries(idx_df, x="date", y="value", title="指数走势（沪深300，演示）"),
            use_container_width=True,
        )
    with colB:
        st.plotly_chart(
            industry_heatmap(demo_industry_perf(), title="行业涨跌（演示）"),
            use_container_width=True,
        )

    st.markdown("## 北向资金")
    nm = demo_north_money(60)
    st.plotly_chart(
        timeseries(nm, x="date", y="net_flow_yi", title="北向累计净流入（亿元，演示）", height=260),
        use_container_width=True,
    )

    # 系统状态
    st.markdown("## 系统状态")
    meta = load_meta()
    if not meta:
        st.info("尚未初始化数据。运行 `uv run stock-cli init --since 2020-01-01` 后再回来看。")
    else:
        st.json(meta, expanded=False)

    if runs:
        st.markdown("## 最近回测")
        recent = runs[:5]
        rows = []
        import json

        for p in recent:
            try:
                cfg = json.loads((p / "config.json").read_text(encoding="utf-8"))
                metrics = (
                    json.loads((p / "metrics.json").read_text(encoding="utf-8"))
                    if (p / "metrics.json").exists()
                    else {}
                )
                rows.append(
                    {
                        "run_id": p.name,
                        "策略": cfg.get("strategy_name"),
                        "区间": f"{cfg.get('start')} → {cfg.get('end')}",
                        "总收益": f"{metrics.get('total_return', 0):.2%}",
                        "夏普": f"{metrics.get('sharpe', 0):.2f}",
                        "最大回撤": f"{metrics.get('max_drawdown', 0):.2%}",
                    }
                )
            except Exception:  # noqa: BLE001
                continue
        if rows:
            st.dataframe(rows, use_container_width=True, hide_index=True)

    st.markdown("---")
    st.markdown(
        "## 快速导航\n\n"
        "- 📊 **市场概览**：今日指数、行业涨跌、北向资金\n"
        "- 🎯 **选股结果**：今日 Top 20 关注列表 + 单股 K 线\n"
        "- ⭐ **自选股监控**：持仓快照与异常告警\n"
        "- 🧪 **策略回测**：交互式跑回测 + 净值曲线 + 月度热力\n"
        "- 🔬 **因子研究**：IC 时序 + 分组净值 + 分布\n"
        "- 🩺 **系统健康**：数据更新状态 + 流水线"
    )


if __name__ == "__main__":
    main()
