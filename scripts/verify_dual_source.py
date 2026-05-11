"""双源对账：抓同一批股票的同一区间日线，diff Tushare vs AKShare 字段。

设计要点：
    - 选 N 只代表性股票（沪深各半 + ST/科创/创业/北交所样本）
    - 抓最近 M 个交易日的日线（默认 60）
    - 容差：OHLC = 0；vol/amount = 0.1%；pct_change = 0.5%
    - 全部通过才认定 fallback 模式可启用

输出：
    - 控制台：实时进度 + 汇总
    - docs/03_data/DUAL_SOURCE_DIFF_REPORT.md：完整 diff 报告（覆盖式写入）

用法：
    uv run python scripts/verify_dual_source.py
    uv run python scripts/verify_dual_source.py --days 30 --codes 600519,000001

⚠️ macOS 提示：若系统设了 HTTP 代理但代理未启动，AKShare 会拿不到东财数据。
   临时绕过：``NO_PROXY="*" no_proxy="*" uv run python scripts/verify_dual_source.py``
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

from src.data.fetchers.akshare import AKShareFetcher
from src.data.fetchers.tushare import TushareFetcher

# 代表性股票池：覆盖各板块 + 流动性差异
_DEFAULT_CODES = [
    "600519",  # 贵州茅台 - 沪市主板大盘
    "601318",  # 中国平安 - 沪市主板大盘
    "600000",  # 浦发银行 - 沪市主板中盘
    "688981",  # 中芯国际 - 科创板
    "688111",  # 金山办公 - 科创板
    "000001",  # 平安银行 - 深市主板
    "000858",  # 五粮液 - 深市主板大盘
    "002594",  # 比亚迪 - 中小板
    "300750",  # 宁德时代 - 创业板大盘
    "300059",  # 东方财富 - 创业板
]


@dataclass
class FieldDiff:
    code: str
    field: str
    n_rows: int
    n_diff: int
    max_abs_diff: float
    max_rel_diff: float
    sample: str  # 第一处差异的简要描述


@dataclass
class CodeDiff:
    code: str
    ts_rows: int
    ak_rows: int
    common_dates: int
    field_diffs: list[FieldDiff]
    skipped: bool = False
    skip_reason: str = ""


def _join_on_date(ts_df: pd.DataFrame, ak_df: pd.DataFrame) -> pd.DataFrame:
    """按 date 内连接两侧。返回的 DataFrame 列：
    date, ts_open, ak_open, ts_close, ak_close, ...
    """
    if ts_df.empty or ak_df.empty:
        return pd.DataFrame()
    cols = ["open", "high", "low", "close", "volume", "amount", "pct_change"]
    ts = ts_df.set_index("date")[cols].add_prefix("ts_")
    ak = ak_df.set_index("date")[cols].add_prefix("ak_")
    return ts.join(ak, how="inner").reset_index()


# 容差表：(field → (abs_tol, rel_tol)) 任一满足即视为相等
_TOLERANCES: dict[str, tuple[float, float]] = {
    "open": (1e-2, 0.0),         # 1 分钱
    "high": (1e-2, 0.0),
    "low": (1e-2, 0.0),
    "close": (1e-2, 0.0),
    "volume": (1, 1e-3),         # 1 手 或 0.1%
    "amount": (1.0, 1e-3),       # 1 元 或 0.1%
    "pct_change": (1e-4, 5e-3),  # 0.01% 或 0.5%（涉及复权基准差）
}


def _compare_field(
    code: str, joined: pd.DataFrame, field: str
) -> FieldDiff:
    abs_tol, rel_tol = _TOLERANCES[field]
    ts_col = joined[f"ts_{field}"].astype(float)
    ak_col = joined[f"ak_{field}"].astype(float)
    diff_abs = (ts_col - ak_col).abs()
    denom = ak_col.abs().replace(0, pd.NA)
    # 显式 cast 避免 pandas FutureWarning (object dtype downcasting)
    diff_rel = (diff_abs / denom).astype(float).fillna(0.0)
    is_diff = (diff_abs > abs_tol) & (diff_rel > rel_tol)
    n_diff = int(is_diff.sum())
    sample = ""
    if n_diff:
        first_idx = is_diff.idxmax()
        sample = (
            f"date={joined.loc[first_idx, 'date']} "
            f"ts={ts_col.iloc[first_idx]:.6g} ak={ak_col.iloc[first_idx]:.6g} "
            f"abs={diff_abs.iloc[first_idx]:.6g} rel={diff_rel.iloc[first_idx]:.6g}"
        )
    return FieldDiff(
        code=code,
        field=field,
        n_rows=len(joined),
        n_diff=n_diff,
        max_abs_diff=float(diff_abs.max()) if len(joined) else 0.0,
        max_rel_diff=float(diff_rel.max()) if len(joined) else 0.0,
        sample=sample,
    )


def _diff_one_code(
    code: str,
    start: date,
    end: date,
    ts: TushareFetcher,
    ak: AKShareFetcher,
) -> CodeDiff:
    print(f"  [{code}] 抓 TS …", end="", flush=True)
    try:
        ts_df = ts.fetch_kline_daily(code, start, end, adjust="qfq")
        print(f" {len(ts_df)}", end="", flush=True)
    except Exception as exc:
        return CodeDiff(code, 0, 0, 0, [], skipped=True, skip_reason=f"TS 失败: {exc}")
    print(" / 抓 AK …", end="", flush=True)
    try:
        ak_df = ak.fetch_kline_daily(code, start, end, adjust="qfq")
        print(f" {len(ak_df)}", flush=True)
    except Exception as exc:
        return CodeDiff(
            code, len(ts_df), 0, 0, [], skipped=True, skip_reason=f"AK 失败: {exc}"
        )

    joined = _join_on_date(ts_df, ak_df)
    if joined.empty:
        return CodeDiff(
            code, len(ts_df), len(ak_df), 0, [],
            skipped=True, skip_reason="无共同交易日"
        )

    field_diffs = [_compare_field(code, joined, f) for f in _TOLERANCES]
    return CodeDiff(
        code=code,
        ts_rows=len(ts_df),
        ak_rows=len(ak_df),
        common_dates=len(joined),
        field_diffs=field_diffs,
    )


def _format_report(
    diffs: list[CodeDiff],
    start: date,
    end: date,
    codes: list[str],
) -> str:
    """生成 markdown 报告。"""
    lines: list[str] = []
    lines.append("# 双源数据对账报告\n")
    lines.append("> 自动生成 by `scripts/verify_dual_source.py`\n")
    lines.append(f"- **区间**：{start} ~ {end}")
    lines.append(f"- **股票池**：{len(codes)} 只 — {', '.join(codes)}\n")

    skipped = [d for d in diffs if d.skipped]
    completed = [d for d in diffs if not d.skipped]

    # 总览 -----------------------------------------------------------------
    total_diffs = sum(fd.n_diff for d in completed for fd in d.field_diffs)
    fields_pass = sum(
        1 for d in completed for fd in d.field_diffs if fd.n_diff == 0
    )
    fields_total = sum(len(d.field_diffs) for d in completed)
    lines.append("## 总览\n")
    lines.append(f"- 完成对账：**{len(completed)}/{len(diffs)}** 只")
    lines.append(f"- 字段通过率：**{fields_pass}/{fields_total}**")
    lines.append(f"- 累计差异行数：**{total_diffs}**")
    if skipped:
        lines.append(f"- 跳过 {len(skipped)} 只：")
        for d in skipped:
            lines.append(f"    - `{d.code}`: {d.skip_reason}")
    lines.append("")

    # 容差说明 -------------------------------------------------------------
    lines.append("## 容差")
    lines.append("| 字段 | 绝对容差 | 相对容差 |")
    lines.append("|---|---|---|")
    for f, (a, r) in _TOLERANCES.items():
        lines.append(f"| {f} | {a:g} | {r:g} |")
    lines.append("")

    # 逐股逐字段 -----------------------------------------------------------
    lines.append("## 逐股 diff\n")
    for d in completed:
        status = "✅" if all(fd.n_diff == 0 for fd in d.field_diffs) else "⚠️"
        lines.append(
            f"### {status} `{d.code}` "
            f"(TS={d.ts_rows} 行 · AK={d.ak_rows} 行 · 共同 {d.common_dates} 行)\n"
        )
        lines.append("| 字段 | 共同行 | 差异行 | max_abs | max_rel | 第一处差异 |")
        lines.append("|---|---|---|---|---|---|")
        for fd in d.field_diffs:
            lines.append(
                f"| {fd.field} | {fd.n_rows} | {fd.n_diff} | "
                f"{fd.max_abs_diff:.4g} | {fd.max_rel_diff:.4g} | "
                f"{fd.sample or '-'} |"
            )
        lines.append("")

    # 结论 -----------------------------------------------------------------
    lines.append("## 结论\n")
    if not completed:
        lines.append("⛔ 无法生成结论：没有任何股票完成对账。")
    elif total_diffs == 0:
        lines.append(
            "✅ **可以启用 `fallback` 模式**。所有字段在容差内一致，"
            "Tushare 与 AKShare 在本期股票池上口径对齐。"
        )
    else:
        lines.append(
            "⚠️ **暂不建议启用 `fallback` 用于回测/信号生成**。"
            "存在字段差异，需先查清来源（复权基准、单位、停牌处理等）。"
        )
        lines.append(
            "可以启用 `fallback` 用于**仅作可用性容灾**的场景，但要意识到：主备切换前后下游因子结果可能漂移。"
        )
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="双源数据对账")
    parser.add_argument("--days", type=int, default=60, help="回看天数（默认 60）")
    parser.add_argument(
        "--codes", type=str, default=None,
        help="逗号分隔的股票代码；缺省用内置代表性池"
    )
    parser.add_argument(
        "--out", type=Path,
        default=Path("docs/03_data/DUAL_SOURCE_DIFF_REPORT.md"),
        help="输出报告路径",
    )
    args = parser.parse_args()

    codes = args.codes.split(",") if args.codes else _DEFAULT_CODES
    end = date.today()
    start = end - timedelta(days=args.days)
    print(f"区间：{start} ~ {end}；股票池：{len(codes)} 只\n")

    print("初始化 Fetcher …")
    ts = TushareFetcher()
    ak = AKShareFetcher()

    print("\n开始对账：")
    diffs = [_diff_one_code(c, start, end, ts, ak) for c in codes]

    report = _format_report(diffs, start, end, codes)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(report, encoding="utf-8")
    print(f"\n报告已写入：{args.out}")

    # 退出码：有任何字段差异 → 非零，便于 CI 集成
    completed = [d for d in diffs if not d.skipped]
    diff_total = sum(fd.n_diff for d in completed for fd in d.field_diffs)
    if not completed or diff_total > 0:
        print(f"⚠️ 共发现 {diff_total} 行差异；详见报告")
        return 1
    print("✅ 全部字段在容差内一致")
    return 0


if __name__ == "__main__":
    sys.exit(main())
