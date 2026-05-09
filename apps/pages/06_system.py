"""系统健康页。

- 数据更新状态（meta/last_update.json）
- 各分区的文件数 / 总大小
- 最近回测列表
- pipeline 触发按钮（占位）
"""

from __future__ import annotations

import json

import streamlit as st  # type: ignore[import-not-found]

from apps._data_access import demo_banner, list_backtest_runs, load_meta
from src.settings import get_settings

st.set_page_config(page_title="系统健康", page_icon="🩺", layout="wide")
st.title("🩺 系统健康")
demo_banner()


# 数据状态
st.markdown("## 数据更新状态")
meta = load_meta()
if not meta:
    st.warning("尚未初始化数据；运行 `uv run stock-cli init --since 2020-01-01`")
else:
    rows = []
    for table, by_key in meta.items():
        if isinstance(by_key, dict):
            for key, value in by_key.items():
                rows.append({"表": table, "键": key, "上次更新": value})
        else:
            rows.append({"表": table, "键": "—", "上次更新": str(by_key)})
    if rows:
        st.dataframe(rows, use_container_width=True, hide_index=True)


# 文件清单
st.markdown("## 数据目录")
paths = get_settings().data
data_dirs = [
    ("processed/kline_daily_qfq", paths.processed / "kline_daily_qfq"),
    ("processed/factors_daily", paths.processed / "factors_daily"),
    ("processed/signals", paths.processed / "signals"),
    ("processed/stock_basic.parquet", paths.processed / "stock_basic.parquet"),
    ("processed/calendar.parquet", paths.processed / "calendar.parquet"),
    ("backtest/runs", paths.root_path / "backtest" / "runs"),
    ("quarantine", paths.quarantine),
]


def _dir_stats(p):  # type: ignore[no-untyped-def]
    if not p.exists():
        return {"存在": "❌", "文件数": 0, "总大小 (MB)": 0.0}
    if p.is_file():
        return {"存在": "✅", "文件数": 1, "总大小 (MB)": p.stat().st_size / 1024 / 1024}
    files = list(p.rglob("*.parquet"))
    size = sum(f.stat().st_size for f in files)
    return {"存在": "✅", "文件数": len(files), "总大小 (MB)": size / 1024 / 1024}


rows = []
for label, p in data_dirs:
    stats = _dir_stats(p)
    rows.append({"路径": label, **stats})
st.dataframe(
    rows,
    use_container_width=True,
    hide_index=True,
    column_config={
        "总大小 (MB)": st.column_config.NumberColumn(format="%.2f"),
    },
)


# 隔离区
st.markdown("## 隔离区（Quarantine）")
quarantine = paths.quarantine
if not quarantine.exists():
    st.success("✅ 隔离区目录不存在（无校验失败的数据）")
else:
    bad = list(quarantine.rglob("*.parquet"))
    if not bad:
        st.success("✅ 当前无校验失败的数据")
    else:
        st.error(f"⚠️ 发现 {len(bad)} 份校验失败数据")
        for f in bad[:20]:
            st.text(str(f.relative_to(paths.root_path)))


# 回测历史
st.markdown("## 回测记录")
runs = list_backtest_runs()
if not runs:
    st.info("尚无回测记录")
else:
    rows = []
    for p in runs[:50]:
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
                    "总收益": metrics.get("total_return", 0),
                    "夏普": metrics.get("sharpe", 0),
                    "最大回撤": metrics.get("max_drawdown", 0),
                }
            )
        except Exception:  # noqa: BLE001
            continue
    st.dataframe(
        rows,
        use_container_width=True,
        hide_index=True,
        column_config={
            "总收益": st.column_config.NumberColumn(format="%.2f%%"),
            "夏普": st.column_config.NumberColumn(format="%.2f"),
            "最大回撤": st.column_config.NumberColumn(format="%.2f%%"),
        },
    )


# 流水线触发提示
st.markdown("## 流水线")
st.markdown(
    """
推荐做法：用 `cron` / `systemd` 调度，而不是从 Dashboard 点击触发。

```bash
# 每个交易日 17:00 拉数据 + 17:30 出信号
0 17 * * 1-5 cd /path/to/stock-analysis && uv run python scripts/daily_pipeline.py
```

如需手动触发（开发调试），用 CLI：

```bash
uv run python scripts/daily_pipeline.py --date 2025-05-09
```
"""
)
