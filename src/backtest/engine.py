"""回测引擎主入口。

简化的事件驱动回测：

- 按交易日逐日推进
- 每日开盘前调用 ``strategy.generate_signals(t-1)``，按信号在 t 日开盘价下单
- 应用全套 A股约束（T+1、涨跌停、停牌、ST、新上市）
- 计算交易成本（佣金、印花税、滑点）
- 输出净值曲线、交易明细、持仓快照、绩效指标

设计目标：单策略 5 年沪深300 < 10s（小 universe，简化逻辑可达）。
"""

from __future__ import annotations

import json
import uuid
from dataclasses import asdict, dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any, Literal

import numpy as np
import pandas as pd
from loguru import logger
from pydantic import BaseModel, Field

from src.backtest.constraints import (
    TradeContext,
    aggregate_pass,
    apply_slippage,
    calc_trade_cost,
    is_st_name,
)
from src.backtest.metrics import Metrics, compute_metrics
from src.exceptions import BacktestDataError, BacktestValidationError
from src.settings import get_settings

# ---------------------------------------------------------------------------
# 配置
# ---------------------------------------------------------------------------


class BacktestConfig(BaseModel):
    """回测配置。字段含义详见 ``docs/02_api/backtest-api.md``。"""

    strategy_name: str
    strategy_params: dict[str, Any] = Field(default_factory=dict)

    start: date
    end: date

    universe: str | list[str] = "all"

    capital: float = Field(default=1_000_000, gt=0)
    max_positions: int = Field(default=10, ge=1)
    position_size: Literal["equal", "score_weighted"] = "equal"

    fee_rate: float = 0.00025
    fee_min: float = 5.0
    stamp_duty: float = 0.0005
    slippage: float = 0.001

    enforce_t_plus_1: bool = True
    enforce_price_limit: bool = True
    enforce_suspension: bool = True
    exclude_st: bool = True
    exclude_new_listing_days: int = 60

    max_drawdown_stop: float | None = None
    stop_loss: float | None = None
    take_profit: float | None = None

    benchmark: str = "000300.SH"

    save_trades: bool = True
    save_positions: bool = True


# ---------------------------------------------------------------------------
# 输出
# ---------------------------------------------------------------------------


@dataclass
class BacktestResult:
    """回测结果。"""

    run_id: str
    config: BacktestConfig
    metrics: Metrics
    equity_curve: pd.Series
    benchmark_curve: pd.Series
    drawdown: pd.Series
    trades: pd.DataFrame
    positions: pd.DataFrame
    signals: pd.DataFrame
    warnings: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# 引擎
# ---------------------------------------------------------------------------


def run_backtest(config: BacktestConfig, *, loader: Any | None = None) -> BacktestResult:
    """执行一次完整回测。"""
    _validate_config(config)
    if loader is None:
        from src.data.loader import Loader

        loader = Loader()

    from src.strategies import get_strategy

    strategy_cls = get_strategy(config.strategy_name)
    strategy = strategy_cls(config.strategy_params, loader=loader)

    universe = _resolve_universe(config.universe, loader, config.end)
    if not universe:
        raise BacktestDataError("universe 为空，无法回测")

    panel = loader.get_kline(universe, config.start, config.end)
    if panel.empty:
        raise BacktestDataError(f"区间 [{config.start}, {config.end}] 无 kline 数据")
    panel["date"] = pd.to_datetime(panel["date"]).dt.date
    panel = panel.sort_values(["date", "code"]).reset_index(drop=True)

    # stock_basic 取 ST / 上市日；缺失则 fallback
    basic = _load_basic(loader, universe)

    trading_days = sorted(panel["date"].unique())
    if not trading_days:
        raise BacktestDataError("未找到交易日")

    # ---------------------------------------------------------------
    # 主循环
    # ---------------------------------------------------------------

    cash = float(config.capital)
    holdings: dict[str, dict[str, Any]] = {}
    equity_records: list[tuple[date, float]] = []
    trades_records: list[dict[str, Any]] = []
    positions_records: list[dict[str, Any]] = []
    signals_records: list[dict[str, Any]] = []
    warnings: list[str] = []

    # 设置策略 universe，避免在循环里重复全市场扫描
    import contextlib

    if hasattr(strategy.params, "universe") and strategy.params.universe is None:
        with contextlib.suppress(Exception):
            strategy.params = strategy.params.model_copy(update={"universe": universe})

    panel_by_date = dict(tuple(panel.groupby("date")))
    # 预计算每日 close 字典，避免主循环里全表扫描
    close_by_date: dict[date, dict[str, float]] = {
        d: dict(zip(g["code"], g["close"], strict=False))
        for d, g in panel_by_date.items()
    }

    for i, today in enumerate(trading_days):
        prev_day = trading_days[i - 1] if i > 0 else today

        # 1. 在 prev_day 收盘后生成信号
        if i > 0:
            try:
                sigset = strategy.generate_signals(prev_day)
            except Exception as exc:  # noqa: BLE001
                logger.warning("strategy.generate_signals failed at {}: {}", prev_day, exc)
                sigset = None
            if sigset is not None:
                for s in sigset.signals:
                    signals_records.append(
                        {
                            "date": prev_day,
                            "code": s.code,
                            "action": s.action,
                            "score": s.score,
                            "reason": json.dumps(s.reason, default=str),
                        }
                    )
        else:
            sigset = None

        # 2. 当日开盘价 / 前一日收盘价
        today_df = panel_by_date.get(today)
        if today_df is None:
            continue
        prev_close_map = close_by_date.get(prev_day, close_by_date.get(today, {}))

        # 3. 卖出（先卖再买）
        if config.stop_loss or config.take_profit:
            for code in list(holdings.keys()):
                holding = holdings[code]
                row = today_df[today_df["code"] == code]
                if row.empty:
                    continue
                price = float(row.iloc[0]["open"])
                ret = price / holding["avg_cost"] - 1
                if (config.stop_loss and ret <= -config.stop_loss) or (
                    config.take_profit and ret >= config.take_profit
                ):
                    cash_delta, trade = _execute_sell(
                        code, holding, today, today_df, prev_close_map, basic, config
                    )
                    if trade is not None:
                        cash += cash_delta
                        trades_records.append(trade)
                        del holdings[code]

        if sigset is not None:
            buy_signals = [s for s in sigset.signals if s.action == "buy"]
            sell_signals = [s for s in sigset.signals if s.action == "sell"]

            for s in sell_signals:
                if s.code in holdings:
                    cash, trade = _execute_sell(
                        s.code,
                        holdings[s.code],
                        today,
                        today_df,
                        prev_close_map,
                        basic,
                        config,
                    )
                    if trade is not None:
                        trades_records.append(trade)
                        del holdings[s.code]

            slots = config.max_positions - len(holdings)
            if slots > 0 and buy_signals:
                buy_signals = sorted(buy_signals, key=lambda x: x.score, reverse=True)[:slots]
                weights = _allocate_weights(buy_signals, config)
                for s in buy_signals:
                    if s.code in holdings:
                        continue
                    today_close = close_by_date.get(today, {})
                    notional_target = weights[s.code] * (cash + _portfolio_value_fast(holdings, today_close))
                    cash_delta, buy_trade, new_holding = _execute_buy(
                        s.code,
                        notional_target,
                        today,
                        today_df,
                        prev_close_map,
                        basic,
                        config,
                    )
                    if new_holding is not None and buy_trade is not None:
                        cash += cash_delta
                        holdings[s.code] = new_holding
                        trades_records.append(buy_trade)

        # 4. mark-to-market
        today_close = close_by_date.get(today, {})
        portfolio_value = cash + _portfolio_value_fast(holdings, today_close)
        equity_records.append((today, portfolio_value))

        # 5. 持仓快照
        if config.save_positions:
            for code, h in holdings.items():
                positions_records.append(
                    {
                        "date": today,
                        "code": code,
                        "shares": h["shares"],
                        "avg_cost": h["avg_cost"],
                        "market_value": h["shares"] * float(today_close.get(code, h["avg_cost"])),
                    }
                )

        # 6. 最大回撤熔断
        if config.max_drawdown_stop and equity_records:
            equity_arr = np.array([e[1] for e in equity_records])
            rolling_max = equity_arr.max()
            dd = (portfolio_value - rolling_max) / rolling_max
            if dd <= -config.max_drawdown_stop:
                warnings.append(
                    f"max_drawdown_stop hit at {today}: dd={dd:.2%}, halting"
                )
                break

    # ---------------------------------------------------------------
    # 结果聚合
    # ---------------------------------------------------------------

    if not equity_records:
        raise BacktestDataError("回测过程未产生任何净值点")

    equity = pd.Series(
        dict(equity_records), name="equity"
    ).sort_index()
    equity.index = pd.to_datetime(equity.index)
    equity_norm = equity / equity.iloc[0]
    drawdown = equity_norm / equity_norm.cummax() - 1

    benchmark_curve = _load_benchmark(loader, config.benchmark, equity.index)

    trades_df = pd.DataFrame(trades_records)
    positions_df = pd.DataFrame(positions_records)
    signals_df = pd.DataFrame(signals_records)

    metrics = compute_metrics(equity_norm, benchmark=benchmark_curve, trades=trades_df)

    run_id = f"{config.strategy_name}_{datetime.now().strftime('%Y%m%dT%H%M%S')}_{uuid.uuid4().hex[:6]}"
    result = BacktestResult(
        run_id=run_id,
        config=config,
        metrics=metrics,
        equity_curve=equity,
        benchmark_curve=benchmark_curve,
        drawdown=drawdown,
        trades=trades_df,
        positions=positions_df,
        signals=signals_df,
        warnings=warnings,
    )
    return result


# ---------------------------------------------------------------------------
# 内部辅助
# ---------------------------------------------------------------------------


def _validate_config(config: BacktestConfig) -> None:
    if config.start >= config.end:
        raise BacktestValidationError(f"start ({config.start}) >= end ({config.end})")
    if config.capital <= 0:
        raise BacktestValidationError("capital 必须 > 0")
    if not 0 <= config.fee_rate <= 0.01:
        raise BacktestValidationError("fee_rate 取值异常")


def _resolve_universe(universe: str | list[str], loader: Any, as_of: date) -> list[str]:
    if isinstance(universe, list):
        return universe
    if universe == "all":
        return list(loader.get_universe(as_of))
    # 预设名称（占位实现：暂不支持 csi300/csi500，先回退到 all）
    if universe in ("csi300", "csi500", "watchlist"):
        logger.warning("universe '{}' 暂不支持，使用 'all'", universe)
        return list(loader.get_universe(as_of))
    raise BacktestValidationError(f"unknown universe: {universe}")


def _load_basic(loader: Any, codes: list[str]) -> pd.DataFrame:
    path = loader.paths.processed / "stock_basic.parquet"
    if not path.exists():
        return pd.DataFrame(columns=["code", "name", "list_date", "status"])
    df = pd.read_parquet(path)
    df = df[df["code"].isin(codes)].copy()
    df["is_st"] = df["name"].apply(is_st_name) if "name" in df.columns else False
    df["list_date"] = pd.to_datetime(df.get("list_date"), errors="coerce")
    return df


def _prev_close_map(panel: pd.DataFrame, today: date, prev_day: date) -> dict[str, float]:
    src = panel[panel["date"] == today] if prev_day == today else panel[panel["date"] == prev_day]
    return dict(zip(src["code"], src["close"], strict=False))


def _allocate_weights(buy_signals: list[Any], config: BacktestConfig) -> dict[str, float]:
    if not buy_signals:
        return {}
    if config.position_size == "equal":
        per = 1.0 / len(buy_signals)
        return {s.code: per for s in buy_signals}
    total = sum(s.score for s in buy_signals)
    if total == 0:
        per = 1.0 / len(buy_signals)
        return {s.code: per for s in buy_signals}
    return {s.code: s.score / total for s in buy_signals}


def _execute_buy(
    code: str,
    notional_target: float,
    today: date,
    today_df: pd.DataFrame,
    prev_close_map: dict[str, float],
    basic: pd.DataFrame,
    config: BacktestConfig,
) -> tuple[float, dict[str, Any] | None, dict[str, Any] | None]:
    row = today_df[today_df["code"] == code]
    if row.empty:
        return 0.0, None, None
    open_price = float(row.iloc[0]["open"])
    is_trading = bool(row.iloc[0].get("is_trading", 1) == 1)
    prev_close = prev_close_map.get(code, open_price)
    info = basic[basic["code"] == code]
    is_st = bool(info.iloc[0]["is_st"]) if not info.empty and "is_st" in info.columns else False
    list_date = (
        info.iloc[0]["list_date"].date()
        if not info.empty and not pd.isna(info.iloc[0].get("list_date"))
        else None
    )
    days_listed = (today - list_date).days if list_date else 9999

    ctx = TradeContext(
        code=code,
        action="buy",
        as_of=today,
        open_price=open_price,
        prev_close=prev_close,
        is_trading=is_trading,
        is_st=is_st,
        days_listed=days_listed,
    )
    ok, _ = aggregate_pass(
        ctx,
        enforce_t1=config.enforce_t_plus_1,
        enforce_limits=config.enforce_price_limit,
        enforce_susp=config.enforce_suspension,
        exclude_st_flag=config.exclude_st,
        new_listing_min_days=config.exclude_new_listing_days,
    )
    if not ok:
        return 0.0, None, None

    fill_price = apply_slippage(open_price, "buy", config.slippage)
    if notional_target <= 0:
        return 0.0, None, None
    shares = int(notional_target // (fill_price * 100)) * 100
    if shares <= 0:
        return 0.0, None, None
    notional = shares * fill_price
    cost = calc_trade_cost(
        action="buy",
        notional=notional,
        fee_rate=config.fee_rate,
        fee_min=config.fee_min,
        stamp_duty=config.stamp_duty,
        slippage=0.0,  # already applied in fill price
    )
    cash_change = -(notional + cost)
    holding = {
        "shares": shares,
        "avg_cost": fill_price,
        "buy_date": today,
    }
    trade = {
        "date": today,
        "code": code,
        "action": "buy",
        "shares": shares,
        "price": fill_price,
        "notional": notional,
        "cost": cost,
        "pnl": np.nan,
        "holding_days": np.nan,
    }
    return cash_change, trade, holding


def _execute_sell(
    code: str,
    holding: dict[str, Any],
    today: date,
    today_df: pd.DataFrame,
    prev_close_map: dict[str, float],
    basic: pd.DataFrame,
    config: BacktestConfig,
) -> tuple[float, dict[str, Any] | None]:
    row = today_df[today_df["code"] == code]
    if row.empty:
        return 0.0, None
    open_price = float(row.iloc[0]["open"])
    is_trading = bool(row.iloc[0].get("is_trading", 1) == 1)
    prev_close = prev_close_map.get(code, open_price)
    info = basic[basic["code"] == code]
    is_st = bool(info.iloc[0]["is_st"]) if not info.empty and "is_st" in info.columns else False

    ctx = TradeContext(
        code=code,
        action="sell",
        as_of=today,
        open_price=open_price,
        prev_close=prev_close,
        is_trading=is_trading,
        is_st=is_st,
        days_listed=9999,  # 卖出时上市天数无关紧要
        holdings_buy_date=holding["buy_date"],
    )
    ok, _ = aggregate_pass(
        ctx,
        enforce_t1=config.enforce_t_plus_1,
        enforce_limits=config.enforce_price_limit,
        enforce_susp=config.enforce_suspension,
        exclude_st_flag=False,  # 已持仓不强制 ST 过滤
        new_listing_min_days=0,
    )
    if not ok:
        return 0.0, None

    fill_price = apply_slippage(open_price, "sell", config.slippage)
    notional = holding["shares"] * fill_price
    cost = calc_trade_cost(
        action="sell",
        notional=notional,
        fee_rate=config.fee_rate,
        fee_min=config.fee_min,
        stamp_duty=config.stamp_duty,
        slippage=0.0,
    )
    cash_change = notional - cost
    pnl = (fill_price - holding["avg_cost"]) * holding["shares"] - cost
    holding_days = (today - holding["buy_date"]).days
    trade = {
        "date": today,
        "code": code,
        "action": "sell",
        "shares": holding["shares"],
        "price": fill_price,
        "notional": notional,
        "cost": cost,
        "pnl": pnl,
        "holding_days": holding_days,
    }
    return cash_change, trade


def _portfolio_value(holdings: dict[str, dict[str, Any]], today_df: pd.DataFrame) -> float:
    """旧 API：保留以兼容外部调用。新代码请用 _portfolio_value_fast。"""
    total = 0.0
    for code, h in holdings.items():
        total += h["shares"] * _last_price(today_df, code, h["avg_cost"])
    return total


def _portfolio_value_fast(
    holdings: dict[str, dict[str, Any]], today_close: dict[str, float]
) -> float:
    total = 0.0
    for code, h in holdings.items():
        total += h["shares"] * float(today_close.get(code, h["avg_cost"]))
    return total


def _last_price(today_df: pd.DataFrame, code: str, fallback: float) -> float:
    row = today_df[today_df["code"] == code]
    if row.empty:
        return float(fallback)
    return float(row.iloc[0]["close"])


def _load_benchmark(loader: Any, benchmark: str, target_index: pd.DatetimeIndex) -> pd.Series:
    """加载基准曲线。当前实现：找不到时返回一条全 1 的常数线。"""
    # 简化：等比净值线（不影响 metrics 框架），真实接入留待 Phase 6
    return pd.Series(
        np.linspace(1.0, 1.0, num=len(target_index)),
        index=target_index,
        name=benchmark,
    )


# ---------------------------------------------------------------------------
# 持久化
# ---------------------------------------------------------------------------


def save_run(result: BacktestResult, root: Path | None = None) -> Path:
    """把回测结果写到 ``data/backtest/runs/{run_id}/``。"""
    settings = get_settings()
    base = root or (settings.data.root_path / "backtest" / "runs" / result.run_id)
    base.mkdir(parents=True, exist_ok=True)
    (base / "config.json").write_text(
        result.config.model_dump_json(indent=2), encoding="utf-8"
    )
    (base / "metrics.json").write_text(
        json.dumps(asdict(result.metrics), indent=2, default=str), encoding="utf-8"
    )
    result.equity_curve.to_frame("equity").to_parquet(base / "equity.parquet")
    if not result.trades.empty:
        result.trades.to_parquet(base / "trades.parquet")
    if not result.positions.empty:
        result.positions.to_parquet(base / "positions.parquet")
    if not result.signals.empty:
        result.signals.to_parquet(base / "signals.parquet")
    return base


def load_run(run_id: str, root: Path | None = None) -> BacktestResult:
    settings = get_settings()
    base = root or (settings.data.root_path / "backtest" / "runs" / run_id)
    if not base.exists():
        raise FileNotFoundError(base)
    config = BacktestConfig.model_validate_json((base / "config.json").read_text(encoding="utf-8"))
    metrics_data = json.loads((base / "metrics.json").read_text(encoding="utf-8"))
    metrics = Metrics(**metrics_data)
    equity = pd.read_parquet(base / "equity.parquet")["equity"]
    trades = (
        pd.read_parquet(base / "trades.parquet")
        if (base / "trades.parquet").exists()
        else pd.DataFrame()
    )
    positions = (
        pd.read_parquet(base / "positions.parquet")
        if (base / "positions.parquet").exists()
        else pd.DataFrame()
    )
    signals = (
        pd.read_parquet(base / "signals.parquet")
        if (base / "signals.parquet").exists()
        else pd.DataFrame()
    )
    drawdown = equity / equity.cummax() - 1
    return BacktestResult(
        run_id=run_id,
        config=config,
        metrics=metrics,
        equity_curve=equity,
        benchmark_curve=pd.Series(dtype=float),
        drawdown=drawdown,
        trades=trades,
        positions=positions,
        signals=signals,
    )


__all__ = [
    "BacktestConfig",
    "BacktestResult",
    "load_run",
    "run_backtest",
    "save_run",
]
