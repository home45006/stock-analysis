"""交互式回测页面（占位实现）。"""

from __future__ import annotations

import json
from datetime import date

import streamlit as st  # type: ignore[import-not-found]

from src.backtest import BacktestConfig, run_backtest
from src.strategies import discover_strategies

st.set_page_config(page_title="策略回测", page_icon="🧪", layout="wide")
st.title("🧪 策略回测")

registry = discover_strategies()
if not registry:
    st.error("未发现策略；检查 src/strategies/")
    st.stop()

cols = st.columns(3)
strategy = cols[0].selectbox("策略", sorted(registry.keys()))
start = cols[1].date_input("起始", value=date(2024, 1, 1))
end = cols[2].date_input("结束", value=date.today())

params_text = st.text_area("策略参数（JSON）", value="{}", height=120)

if st.button("跑回测", type="primary"):
    try:
        params = json.loads(params_text)
    except json.JSONDecodeError as exc:
        st.error(f"参数 JSON 解析失败: {exc}")
        st.stop()

    cfg = BacktestConfig(
        strategy_name=strategy,
        strategy_params=params,
        start=start,
        end=end,
    )
    with st.spinner("running ..."):
        try:
            result = run_backtest(cfg)
        except Exception as exc:  # noqa: BLE001
            st.error(f"回测失败: {exc}")
            st.stop()

    st.success(f"完成 - run_id: {result.run_id}")
    st.json(result.metrics.to_dict())
    st.line_chart(result.equity_curve / result.equity_curve.iloc[0], use_container_width=True)
    if not result.trades.empty:
        st.subheader("交易明细")
        st.dataframe(result.trades, use_container_width=True)
