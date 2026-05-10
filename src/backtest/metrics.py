"""绩效指标计算（按 ``docs/02_api/backtest-api.md::Metrics``）。"""

from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd


@dataclass
class Metrics:
    total_return: float = 0.0
    annual_return: float = 0.0
    excess_return: float = 0.0
    max_drawdown: float = 0.0
    max_drawdown_duration: int = 0
    volatility: float = 0.0
    sharpe: float = 0.0
    sortino: float = 0.0
    calmar: float = 0.0
    win_rate: float = 0.0
    profit_loss_ratio: float = 0.0
    avg_holding_days: float = 0.0
    turnover: float = 0.0
    trade_count: int = 0
    information_ratio: float = 0.0
    beta: float = 0.0
    alpha: float = 0.0

    def to_dict(self) -> dict[str, float]:
        return {k: (v if not isinstance(v, float) else round(v, 6)) for k, v in asdict(self).items()}


def _safe_div(a: float, b: float) -> float:
    if b == 0 or np.isnan(b):
        return 0.0
    return a / b


def compute_metrics(
    equity: pd.Series,
    *,
    benchmark: pd.Series | None = None,
    trades: pd.DataFrame | None = None,
    rf: float = 0.02,
    periods_per_year: int = 252,
) -> Metrics:
    """计算全套指标。``equity`` 必须是按交易日 index 的 Series。"""
    if equity.empty or len(equity) < 2:
        return Metrics()

    rets = equity.pct_change().dropna()
    total_return = float(equity.iloc[-1] / equity.iloc[0] - 1)
    annual = float(_annualize(rets, periods_per_year))
    vol = float(rets.std(ddof=0) * np.sqrt(periods_per_year))
    excess_rets = rets - rf / periods_per_year
    sharpe = float(_safe_div(excess_rets.mean() * periods_per_year, vol))
    downside = rets[rets < 0]
    downside_vol = float(downside.std(ddof=0) * np.sqrt(periods_per_year)) if len(downside) else 0.0
    sortino = float(_safe_div(excess_rets.mean() * periods_per_year, downside_vol))
    max_dd, max_dd_dur = _max_drawdown(equity)
    calmar = float(_safe_div(annual, abs(max_dd)))

    excess = 0.0
    info_ratio = 0.0
    beta = 0.0
    alpha = 0.0
    if benchmark is not None and not benchmark.empty:
        bench = benchmark.reindex(equity.index).ffill()
        bench_rets = bench.pct_change().dropna()
        common = rets.index.intersection(bench_rets.index)
        if len(common) > 5:
            r = rets.loc[common]
            br = bench_rets.loc[common]
            excess = float((r - br).sum())
            tracking = float((r - br).std(ddof=0) * np.sqrt(periods_per_year))
            info_ratio = float(_safe_div((r - br).mean() * periods_per_year, tracking))
            cov = float(np.cov(r, br, ddof=0)[0, 1])
            beta = float(_safe_div(cov, br.var(ddof=0)))
            alpha = float(annual - rf - beta * (br.mean() * periods_per_year - rf))

    win_rate, pl_ratio, hold_days, trade_count = _trade_stats(trades)
    turnover = _turnover(trades, equity)

    return Metrics(
        total_return=total_return,
        annual_return=annual,
        excess_return=excess,
        max_drawdown=max_dd,
        max_drawdown_duration=max_dd_dur,
        volatility=vol,
        sharpe=sharpe,
        sortino=sortino,
        calmar=calmar,
        win_rate=win_rate,
        profit_loss_ratio=pl_ratio,
        avg_holding_days=hold_days,
        turnover=turnover,
        trade_count=trade_count,
        information_ratio=info_ratio,
        beta=beta,
        alpha=alpha,
    )


def _annualize(rets: pd.Series, periods_per_year: int) -> float:
    if rets.empty:
        return 0.0
    cum = (1 + rets).prod()
    if cum <= 0:
        return -1.0
    n = len(rets)
    return float(cum ** (periods_per_year / n) - 1)


def _max_drawdown(equity: pd.Series) -> tuple[float, int]:
    rolling_max = equity.cummax()
    drawdown = (equity - rolling_max) / rolling_max
    max_dd = float(drawdown.min())
    # 持续天数：从 high 到下一次创新高
    longest = 0
    cur = 0
    for d, m in zip(equity.values, rolling_max.values, strict=True):
        if d < m:
            cur += 1
            longest = max(longest, cur)
        else:
            cur = 0
    return max_dd, longest


def _trade_stats(trades: pd.DataFrame | None) -> tuple[float, float, float, int]:
    if trades is None or trades.empty:
        return 0.0, 0.0, 0.0, 0
    closed = trades[trades.get("pnl").notna()] if "pnl" in trades.columns else pd.DataFrame()
    if closed.empty:
        return 0.0, 0.0, 0.0, len(trades)
    wins = closed[closed["pnl"] > 0]
    losses = closed[closed["pnl"] < 0]
    win_rate = float(_safe_div(len(wins), len(closed)))
    avg_win = float(wins["pnl"].mean()) if not wins.empty else 0.0
    avg_loss = float(losses["pnl"].mean()) if not losses.empty else 0.0
    pl_ratio = float(_safe_div(avg_win, abs(avg_loss))) if avg_loss != 0 else 0.0
    hold_days = float(closed.get("holding_days", pd.Series([0])).mean())
    return win_rate, pl_ratio, hold_days, len(trades)


def _turnover(trades: pd.DataFrame | None, equity: pd.Series) -> float:
    if trades is None or trades.empty or equity.empty:
        return 0.0
    if "notional" not in trades.columns:
        return 0.0
    return float(_safe_div(trades["notional"].abs().sum(), float(equity.iloc[0])))


__all__ = ["Metrics", "compute_metrics"]
