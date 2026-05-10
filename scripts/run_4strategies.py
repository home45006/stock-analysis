"""一键跑 4 策略 5 年回测，共享 Loader（缓存命中）+ 输出对比报告。"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.backtest import BacktestConfig, run_backtest, save_run, write_report  # noqa: E402
from src.data.loader import Loader  # noqa: E402

STRATEGIES = [
    ("trend_ma", {"short_window": 5, "long_window": 20, "vol_filter": 1.2}),
    ("macd_momentum", {"fast": 12, "slow": 26, "signal_period": 9, "min_hist": 0.0}),
    (
        "oversold_rebound",
        {"rsi_window": 14, "rsi_threshold": 30.0, "drawdown_threshold": 0.10, "drawdown_window": 20},
    ),
    (
        "industry_rotation",
        {"momentum_window": 20, "top_k_per_industry": 3, "min_momentum": 0.0},
    ),
]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--start", default="2021-06-01")
    parser.add_argument("--end", default="2026-05-08")
    parser.add_argument("--capital", type=float, default=1_000_000)
    parser.add_argument("--max-positions", type=int, default=5)
    parser.add_argument("--out", default="data/backtest/comparison.md")
    args = parser.parse_args(argv)

    start = datetime.strptime(args.start, "%Y-%m-%d").date()
    end = datetime.strptime(args.end, "%Y-%m-%d").date()

    # 共享 loader（跨策略共享 kline 缓存）
    loader = Loader()

    summaries = []
    for name, params in STRATEGIES:
        print(f"\n=== {name} ===", flush=True)
        cfg = BacktestConfig(
            strategy_name=name,
            strategy_params=params,
            start=start,
            end=end,
            universe="all",
            capital=args.capital,
            max_positions=args.max_positions,
        )
        t0 = time.time()
        result = run_backtest(cfg, loader=loader)
        elapsed = time.time() - t0
        base = save_run(result)
        write_report(result, base / "REPORT.md")
        m = result.metrics
        summaries.append(
            {
                "strategy": name,
                "params": params,
                "run_id": result.run_id,
                "elapsed_s": round(elapsed, 1),
                "trades": m.trade_count,
                "total_return": m.total_return,
                "annual_return": m.annual_return,
                "max_drawdown": m.max_drawdown,
                "volatility": m.volatility,
                "sharpe": m.sharpe,
                "calmar": m.calmar,
                "win_rate": m.win_rate,
            }
        )
        print(
            f"  -> {result.run_id}\n"
            f"     elapsed={elapsed:.1f}s trades={m.trade_count}\n"
            f"     total_return={m.total_return:.2%} annual={m.annual_return:.2%}\n"
            f"     max_dd={m.max_drawdown:.2%} sharpe={m.sharpe:.2f}",
            flush=True,
        )

    # 写对比报告
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# 4 策略 5 年回测对比（合成数据）",
        "",
        f"区间：{start} → {end}；初始资金 {args.capital:,.0f}；最大持仓 {args.max_positions}",
        "基础数据：30 只股票 × 5 年合成日 K（见 `scripts/seed_synthetic_data.py`）",
        "",
        "| 策略 | 总收益 | 年化 | 最大回撤 | 波动 | 夏普 | 卡玛 | 交易笔数 | 耗时 |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for s in summaries:
        lines.append(
            f"| {s['strategy']} "
            f"| {s['total_return']:+.2%} "
            f"| {s['annual_return']:+.2%} "
            f"| {s['max_drawdown']:+.2%} "
            f"| {s['volatility']:.2%} "
            f"| {s['sharpe']:.2f} "
            f"| {s['calmar']:.2f} "
            f"| {s['trades']} "
            f"| {s['elapsed_s']:.1f}s |"
        )
    lines.append("")
    lines.append("## 详细 run_id")
    for s in summaries:
        lines.append(f"- **{s['strategy']}**：`{s['run_id']}`，参数 {json.dumps(s['params'], ensure_ascii=False)}")

    out_path.write_text("\n".join(lines), encoding="utf-8")
    print(f"\nwrote comparison: {out_path}")
    print("\n" + "\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
