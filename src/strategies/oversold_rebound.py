"""超卖反弹策略：RSI 低于阈值，且短期回撤显著，等反弹。"""

from __future__ import annotations

from datetime import date, timedelta

import pandas as pd
from pydantic import BaseModel, Field

from src.indicators import risk as r
from src.indicators import technical as t
from src.strategies.base import Signal, SignalSet, Strategy


class OversoldReboundParams(BaseModel):
    rsi_window: int = Field(14, ge=2, le=60)
    rsi_threshold: float = Field(30.0, ge=5, le=50)
    drawdown_threshold: float = Field(0.10, ge=0.02, le=0.5, description="近 N 日最大回撤阈值")
    drawdown_window: int = Field(20, ge=5, le=120)
    universe: list[str] | None = None


class OversoldRebound(Strategy):
    name = "oversold_rebound"
    version = "0.1.0"
    description = "RSI 超卖 + 显著回撤后的均值回归机会"

    @classmethod
    def config_schema(cls) -> type[BaseModel]:
        return OversoldReboundParams

    def generate_signals(self, as_of: date) -> SignalSet:
        codes = list(self.params.universe or self.loader.get_universe(as_of))
        signals: list[Signal] = []
        if not codes:
            return self._empty(as_of)

        lookback = max(self.params.rsi_window, self.params.drawdown_window) * 3 + 20
        panel = self.loader.get_kline(codes, as_of - timedelta(days=lookback), as_of)
        if panel.empty:
            return self._empty(as_of)
        panel["date"] = pd.to_datetime(panel["date"]).dt.date

        for code, group in panel.groupby("code", sort=False):
            sub = group.sort_values("date")
            if len(sub) < self.params.drawdown_window:
                continue
            close = sub["close"].astype(float).reset_index(drop=True)
            rsi_val = t.rsi(close, self.params.rsi_window).iloc[-1]
            dd = r.max_drawdown(close, self.params.drawdown_window).iloc[-1]
            if pd.isna(rsi_val) or pd.isna(dd):
                continue

            if (
                rsi_val < self.params.rsi_threshold
                and abs(dd) >= self.params.drawdown_threshold
            ):
                # RSI 越低、回撤越深，分数越高
                score = float(
                    min(
                        100.0,
                        50 + (self.params.rsi_threshold - rsi_val) + abs(dd) * 100,
                    )
                )
                signals.append(
                    Signal(
                        code=code,
                        action="buy",
                        score=max(0.0, min(100.0, score)),
                        reason={"rsi": float(rsi_val), "drawdown": float(dd)},
                    )
                )
        return SignalSet(
            strategy_name=self.name,
            strategy_version=self.version,
            as_of=as_of,
            signals=signals,
            params_hash=self.params_hash(),
        )

    def describe(self, signal: Signal) -> str:
        r = signal.reason
        return (
            f"{signal.code}: RSI{self.params.rsi_window}={r['rsi']:.1f} 触及超卖阈值，"
            f"近 {self.params.drawdown_window} 日回撤 {r['drawdown']:.1%}"
        )

    def _empty(self, as_of: date) -> SignalSet:
        return SignalSet(
            strategy_name=self.name,
            strategy_version=self.version,
            as_of=as_of,
            signals=[],
            params_hash=self.params_hash(),
        )


__all__ = ["OversoldRebound", "OversoldReboundParams"]
