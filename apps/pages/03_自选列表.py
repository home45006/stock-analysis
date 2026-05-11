"""自选股监控页。

读取 ``config/watchlist.yaml`` 的 holdings，渲染：
- 持仓快照表（成本/现价/浮盈）
- 持仓收益时序（按 holding 加权）
- 持仓敞口饼图
- 异动提醒（连续涨跌停 / 大幅回撤）
"""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import streamlit as st  # type: ignore[import-not-found]
import yaml

from apps._charts import GREEN, RED, industry_pie, timeseries
from apps._data_access import (
    code_name_map,
    demo_banner,
    demo_kline,
    is_demo_mode,
    load_basic,
    load_kline,
)

st.set_page_config(page_title="自选股监控", page_icon="⭐", layout="wide")
st.title("⭐ 自选股监控")
demo_banner()

watchlist_path = Path("config/watchlist.yaml")
if not watchlist_path.exists():
    st.info(
        "尚未配置 `config/watchlist.yaml`。下方使用演示持仓。"
        "正式使用请按 `docs/07_ops/CONFIG_REFERENCE.md` 创建。"
    )
    holdings = [
        {"code": "600519", "cost": 1680.0, "shares": 100},
        {"code": "000001", "cost": 12.5, "shares": 5000},
        {"code": "300750", "cost": 230.0, "shares": 200},
    ]
else:
    data = yaml.safe_load(watchlist_path.read_text(encoding="utf-8")) or {}
    holdings = data.get("holdings", [])
    if not holdings:
        st.warning("watchlist.yaml 中 holdings 为空")
        st.stop()


# 取每只股票最新价（真实 / demo）
def _latest_price(code: str) -> tuple[float, pd.DataFrame]:
    if is_demo_mode():
        df = demo_kline(code, 90)
    else:
        df = load_kline(code, date.today() - timedelta(days=90), date.today())
        if df.empty:
            df = demo_kline(code, 90)
    df = df.sort_values("date")
    return float(df["close"].iloc[-1]), df


basic = load_basic()
industry_map = {}
if not basic.empty and "industry_l1" in basic.columns:
    industry_map = dict(zip(basic["code"].astype(str), basic["industry_l1"].fillna("unknown"), strict=False))
name_map = code_name_map()

rows = []
all_klines: dict[str, pd.DataFrame] = {}
total_cost = 0.0
total_market = 0.0
for h in holdings:
    code = str(h["code"])
    price, kline = _latest_price(code)
    cost = float(h["cost"])
    shares = int(h["shares"])
    cost_value = cost * shares
    market_value = price * shares
    pnl = market_value - cost_value
    pnl_pct = pnl / cost_value if cost_value else 0.0
    rows.append(
        {
            "代码": code,
            "名称": name_map.get(code, ""),
            "行业": industry_map.get(code, "unknown") if industry_map else "unknown",
            "成本价": cost,
            "现价": price,
            "持仓": shares,
            "成本市值": cost_value,
            "当前市值": market_value,
            "浮盈": pnl,
            "浮盈%": pnl_pct,
        }
    )
    all_klines[code] = kline
    total_cost += cost_value
    total_market += market_value

# 顶部 metric
cols = st.columns(4)
cols[0].metric("持仓数", len(holdings))
cols[1].metric("成本市值", f"{total_cost:,.0f}")
total_pnl = total_market - total_cost
cols[2].metric(
    "当前市值",
    f"{total_market:,.0f}",
    delta=f"{total_pnl:+,.0f}",
    delta_color="inverse",  # 红涨绿跌
)
cols[3].metric(
    "总浮盈%",
    f"{(total_pnl / total_cost) * 100:+.2f}%" if total_cost else "—",
)

# 持仓表
st.markdown("## 持仓快照")
df = pd.DataFrame(rows)
styled = df.style.format(
    {
        "成本价": "{:.2f}",
        "现价": "{:.2f}",
        "成本市值": "{:,.0f}",
        "当前市值": "{:,.0f}",
        "浮盈": "{:+,.0f}",
        "浮盈%": "{:+.2%}",
    }
).map(
    lambda v: f"color: {RED}" if isinstance(v, (int, float)) and v > 0 else f"color: {GREEN}",
    subset=["浮盈", "浮盈%"],
)
st.dataframe(styled, use_container_width=True, hide_index=True)

# 持仓敞口饼图 + 行业分布
colA, colB = st.columns(2)
with colA:
    st.markdown("### 持仓敞口（按市值）")
    expo = pd.Series({r["代码"]: r["当前市值"] for r in rows})
    st.plotly_chart(industry_pie(expo, title="", hole=0.5), use_container_width=True)

with colB:
    st.markdown("### 行业敞口")
    by_ind = df.groupby("行业")["当前市值"].sum().sort_values(ascending=False)
    st.plotly_chart(industry_pie(by_ind, title=""), use_container_width=True)


# 组合净值时序
st.markdown("## 组合净值（持仓加权，最近 90 天）")
all_dates = sorted({d for kl in all_klines.values() for d in pd.to_datetime(kl["date"])})
shares_map = {str(h["code"]): int(h["shares"]) for h in holdings}
portfolio = []
for d in all_dates:
    val = 0.0
    for code, kl in all_klines.items():
        kl2 = kl.copy()
        kl2["date"] = pd.to_datetime(kl2["date"])
        match = kl2[kl2["date"] == d]
        if not match.empty:
            val += float(match["close"].iloc[0]) * shares_map[code]
    portfolio.append({"date": d, "组合市值": val})
port_df = pd.DataFrame(portfolio)
if not port_df.empty:
    port_df["归一化"] = port_df["组合市值"] / port_df["组合市值"].iloc[0]
    st.plotly_chart(
        timeseries(port_df, x="date", y=["归一化"], title="（首日 = 1.0）", height=320),
        use_container_width=True,
    )

# 异动提醒
st.markdown("## ⚠️ 异动提醒")
alerts = []
for r in rows:
    code = r["代码"]
    label = f"{code} {name_map.get(code, '')}".strip()
    kl = all_klines[code].sort_values("date").tail(20)
    if len(kl) >= 2:
        ret_1d = float(kl["close"].iloc[-1] / kl["close"].iloc[-2] - 1)
        if abs(ret_1d) >= 0.07:
            alerts.append(f"📌 **{label}** 当日波动 {ret_1d:+.2%}")
        peak = float(kl["close"].max())
        cur = float(kl["close"].iloc[-1])
        if peak > 0 and (cur - peak) / peak <= -0.10:
            alerts.append(f"📌 **{label}** 距 20 日高点回撤 {(cur - peak) / peak:+.2%}")
    if r["浮盈%"] <= -0.10:
        alerts.append(f"⛔ **{label}** 浮亏 {r['浮盈%']:+.2%}（建议复盘止损规则）")
    if r["浮盈%"] >= 0.25:
        alerts.append(f"🎯 **{label}** 浮盈 {r['浮盈%']:+.2%}（建议复盘止盈规则）")

if alerts:
    for a in alerts:
        st.markdown(a)
else:
    st.success("当前无异动")
