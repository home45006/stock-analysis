"""策略回测页。

- 配置参数 → 在线跑回测
- 净值曲线 + 基准 + 回撤区域 + 月度收益热力 + 交易明细
- 历史回测列表（左侧栏）
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pandas as pd
import streamlit as st  # type: ignore[import-not-found]

from apps._charts import (
    drawdown_area,
    equity_curve,
    monthly_returns_heatmap,
)
from apps._data_access import attach_names, demo_banner, list_backtest_runs
from src.backtest import BacktestConfig, run_backtest
from src.strategies import discover_strategies

st.set_page_config(page_title="策略回测", page_icon="🧪", layout="wide")
st.title("🧪 策略回测")
demo_banner()

registry = discover_strategies()
if not registry:
    st.error("未发现策略；检查 src/strategies/")
    st.stop()


# 左侧：参数 + 历史
with st.sidebar:
    st.markdown("### 参数")
    strategy = st.selectbox("策略", sorted(registry.keys()))
    start = st.date_input("起始", value=date(2024, 1, 1), key="bt_start")
    end = st.date_input("结束", value=date.today(), key="bt_end")
    universe = st.text_input("Universe（逗号分隔）", value="600519,000001,000002")
    capital = st.number_input("初始资金", min_value=10_000, value=1_000_000, step=10_000)
    max_pos = st.number_input("最大持仓数", min_value=1, value=5)
    enforce_t1 = st.checkbox("启用 T+1", value=True)
    enforce_limit = st.checkbox("启用涨跌停拒单", value=True)
    exclude_st = st.checkbox("剔除 ST", value=True)
    params_text = st.text_area("策略参数（JSON）", value="{}", height=120)

    st.markdown("---")
    st.markdown("### 历史回测")
    runs = list_backtest_runs()[:20]
    selected_run: Path | None = None
    if runs:
        labels = [p.name for p in runs]
        choice = st.selectbox("查看历史", ["（不加载）"] + labels)
        if choice != "（不加载）":
            selected_run = next(p for p in runs if p.name == choice)


def _render_result(
    *,
    metrics: dict,
    equity: pd.Series,
    drawdown: pd.Series | None,
    trades: pd.DataFrame,
    config: dict | None = None,
    title_prefix: str = "",
) -> None:
    # 指标 metric 卡
    cols = st.columns(5)
    cols[0].metric("总收益", f"{metrics.get('total_return', 0):.2%}")
    cols[1].metric("年化", f"{metrics.get('annual_return', 0):.2%}")
    cols[2].metric("最大回撤", f"{metrics.get('max_drawdown', 0):.2%}")
    cols[3].metric("夏普", f"{metrics.get('sharpe', 0):.2f}")
    cols[4].metric("胜率", f"{metrics.get('win_rate', 0):.1%}")

    cols2 = st.columns(5)
    cols2[0].metric("年化波动", f"{metrics.get('volatility', 0):.2%}")
    cols2[1].metric("索提诺", f"{metrics.get('sortino', 0):.2f}")
    cols2[2].metric("卡玛", f"{metrics.get('calmar', 0):.2f}")
    cols2[3].metric("盈亏比", f"{metrics.get('profit_loss_ratio', 0):.2f}")
    cols2[4].metric("交易笔数", int(metrics.get("trade_count", 0)))

    # 净值 + 回撤
    eq_norm = equity / equity.iloc[0] if not equity.empty else equity
    st.plotly_chart(equity_curve(eq_norm, title=f"{title_prefix}净值曲线"), use_container_width=True)
    st.plotly_chart(drawdown_area(eq_norm, title=f"{title_prefix}回撤"), use_container_width=True)
    st.plotly_chart(
        monthly_returns_heatmap(eq_norm, title=f"{title_prefix}月度收益"),
        use_container_width=True,
    )

    # 交易明细
    st.markdown("### 交易明细")
    if trades is None or trades.empty:
        st.info("本次回测未产生交易")
    else:
        st.dataframe(attach_names(trades), use_container_width=True, hide_index=True, height=380)

    if config is not None:
        with st.expander("配置 JSON"):
            st.json(config)


# 主体：跑新回测 vs 看历史
if selected_run is not None:
    st.success(f"加载历史：{selected_run.name}")
    metrics = json.loads((selected_run / "metrics.json").read_text(encoding="utf-8"))
    cfg = json.loads((selected_run / "config.json").read_text(encoding="utf-8"))
    eq = pd.read_parquet(selected_run / "equity.parquet")["equity"]
    trades = (
        pd.read_parquet(selected_run / "trades.parquet")
        if (selected_run / "trades.parquet").exists()
        else pd.DataFrame()
    )
    _render_result(metrics=metrics, equity=eq, drawdown=None, trades=trades, config=cfg)
else:
    if st.button("🚀 跑回测", type="primary"):
        try:
            params = json.loads(params_text)
        except json.JSONDecodeError as exc:
            st.error(f"参数 JSON 解析失败: {exc}")
            st.stop()

        univ_arg: str | list[str] = (
            [c.strip() for c in universe.split(",") if c.strip()] if universe else "all"
        )

        cfg = BacktestConfig(
            strategy_name=strategy,
            strategy_params=params,
            start=start,
            end=end,
            universe=univ_arg,
            capital=float(capital),
            max_positions=int(max_pos),
            enforce_t_plus_1=enforce_t1,
            enforce_price_limit=enforce_limit,
            exclude_st=exclude_st,
        )
        with st.spinner("running ..."):
            try:
                result = run_backtest(cfg)
            except Exception as exc:  # noqa: BLE001
                st.error(f"回测失败: {exc}")
                st.stop()

        st.success(f"完成 - run_id: {result.run_id}")
        _render_result(
            metrics=result.metrics.to_dict(),
            equity=result.equity_curve,
            drawdown=result.drawdown,
            trades=result.trades,
            config=cfg.model_dump(mode="json"),
        )
    else:
        st.info("👆 在左侧设置参数后点击「🚀 跑回测」")
