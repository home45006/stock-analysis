"""回测报告生成（Markdown）。"""

from __future__ import annotations

from pathlib import Path

from src.backtest.engine import BacktestResult

_TEMPLATE = """# 回测报告：{run_id}

## 基本信息

- **策略**：{strategy_name} v{strategy_version}
- **参数**：{strategy_params}
- **区间**：{start} → {end}
- **股票池**：{universe}
- **初始资金**：{capital:,.0f}
- **基准**：{benchmark}

## 绩效指标

| 指标 | 数值 |
|---|---|
| 累计收益 | {total_return:.2%} |
| 年化收益 | {annual_return:.2%} |
| 超额收益 | {excess_return:.2%} |
| 年化波动 | {volatility:.2%} |
| 最大回撤 | {max_drawdown:.2%} |
| 最长回撤天数 | {max_drawdown_duration} |
| 夏普比 | {sharpe:.2f} |
| 索提诺 | {sortino:.2f} |
| 卡玛比 | {calmar:.2f} |
| 胜率 | {win_rate:.1%} |
| 盈亏比 | {profit_loss_ratio:.2f} |
| 平均持仓天数 | {avg_holding_days:.1f} |
| 换手率 | {turnover:.2f} |
| 交易笔数 | {trade_count} |
| 信息比率 | {information_ratio:.2f} |
| Beta | {beta:.2f} |
| Alpha | {alpha:.2%} |

## 告警

{warnings_md}

## 交易摘要

总交易笔数：{trade_count}；其中买入：{buy_count}，卖出：{sell_count}

"""


def generate_markdown(result: BacktestResult) -> str:
    cfg = result.config
    m = result.metrics

    if "action" in result.trades.columns:
        buy_count = int((result.trades["action"] == "buy").sum())
        sell_count = int((result.trades["action"] == "sell").sum())
    else:
        buy_count = sell_count = 0

    warnings_md = (
        "_无_"
        if not result.warnings
        else "\n".join(f"- {w}" for w in result.warnings)
    )

    strategy_version = ""
    try:
        from src.strategies import get_strategy

        strategy_version = get_strategy(cfg.strategy_name).version
    except Exception:  # noqa: BLE001
        strategy_version = "?"

    return _TEMPLATE.format(
        run_id=result.run_id,
        strategy_name=cfg.strategy_name,
        strategy_version=strategy_version,
        strategy_params=cfg.strategy_params,
        start=cfg.start,
        end=cfg.end,
        universe=cfg.universe,
        capital=cfg.capital,
        benchmark=cfg.benchmark,
        total_return=m.total_return,
        annual_return=m.annual_return,
        excess_return=m.excess_return,
        volatility=m.volatility,
        max_drawdown=m.max_drawdown,
        max_drawdown_duration=m.max_drawdown_duration,
        sharpe=m.sharpe,
        sortino=m.sortino,
        calmar=m.calmar,
        win_rate=m.win_rate,
        profit_loss_ratio=m.profit_loss_ratio,
        avg_holding_days=m.avg_holding_days,
        turnover=m.turnover,
        trade_count=m.trade_count,
        information_ratio=m.information_ratio,
        beta=m.beta,
        alpha=m.alpha,
        warnings_md=warnings_md,
        buy_count=buy_count,
        sell_count=sell_count,
    )


def write_report(result: BacktestResult, dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(generate_markdown(result), encoding="utf-8")
    return dest


__all__ = ["generate_markdown", "write_report"]
