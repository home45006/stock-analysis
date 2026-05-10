"""MACD 动量策略：DIF 由负转正且高于 signal 线。"""

from __future__ import annotations

from datetime import date, timedelta

import pandas as pd
from pydantic import BaseModel, Field

from src.indicators import technical as t
from src.strategies.base import Signal, SignalSet, Strategy


class MACDMomentumParams(BaseModel):
    fast: int = Field(12, ge=2, le=60)
    slow: int = Field(26, ge=5, le=120)
    signal_period: int = Field(9, ge=2, le=30)
    min_hist: float = Field(0.0, description="MACD 柱最小阈值（绝对值）")
    universe: list[str] | None = None


class MACDMomentum(Strategy):
    name = "macd_momentum"
    version = "0.1.0"
    description = "MACD 金叉 + 柱状图由负转正"

    @classmethod
    def config_schema(cls) -> type[BaseModel]:
        return MACDMomentumParams

    def generate_signals(self, as_of: date) -> SignalSet:
        codes = list(self.params.universe or self.loader.get_universe(as_of))
        signals: list[Signal] = []
        if not codes:
            return self._empty(as_of)

        lookback = self.params.slow + self.params.signal_period + 30
        panel = self.loader.get_kline(codes, as_of - timedelta(days=lookback * 2), as_of)
        if panel.empty:
            return self._empty(as_of)
        panel["date"] = pd.to_datetime(panel["date"]).dt.date

        for code, group in panel.groupby("code", sort=False):
            sub = group.sort_values("date")
            if len(sub) < self.params.slow + self.params.signal_period:
                continue
            close = sub["close"].astype(float).reset_index(drop=True)
            macd_df = t.macd(
                close,
                fast=self.params.fast,
                slow=self.params.slow,
                signal=self.params.signal_period,
            )
            dif = macd_df["dif"].iloc[-1]
            dea = macd_df["dea"].iloc[-1]
            hist = macd_df["hist"].iloc[-1]
            hist_prev = macd_df["hist"].iloc[-2]
            if any(pd.isna(x) for x in (dif, dea, hist, hist_prev)):
                continue

            golden = hist_prev <= 0 < hist  # 柱由负转正
            strong = abs(hist) >= self.params.min_hist
            if golden and strong:
                score = float(min(100.0, 50 + 100 * abs(hist) + 10 * (dif - dea)))
                signals.append(
                    Signal(
                        code=code,
                        action="buy",
                        score=max(0.0, min(100.0, score)),
                        reason={
                            "dif": float(dif),
                            "dea": float(dea),
                            "hist": float(hist),
                            "hist_prev": float(hist_prev),
                        },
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
            f"{signal.code}: MACD 金叉 DIF={r['dif']:.3f} DEA={r['dea']:.3f} "
            f"柱由 {r['hist_prev']:.3f} 翻正至 {r['hist']:.3f}"
        )

    def _empty(self, as_of: date) -> SignalSet:
        return SignalSet(
            strategy_name=self.name,
            strategy_version=self.version,
            as_of=as_of,
            signals=[],
            params_hash=self.params_hash(),
        )


__all__ = ["MACDMomentum", "MACDMomentumParams"]
