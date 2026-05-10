"""趋势策略：短均线上穿长均线 + 量能放大。"""

from __future__ import annotations

from datetime import date, timedelta

import pandas as pd
from pydantic import BaseModel, Field

from src.indicators import technical as t
from src.strategies.base import Signal, SignalSet, Strategy


class TrendMAParams(BaseModel):
    short_window: int = Field(5, ge=2, le=60, description="短均线窗口")
    long_window: int = Field(20, ge=5, le=250, description="长均线窗口")
    vol_filter: float = Field(1.5, ge=0.5, description="量比阈值")
    universe: list[str] | None = Field(default=None, description="股票池；None 表示由调用方传入")


class TrendMA(Strategy):
    name = "trend_ma"
    version = "0.1.0"
    description = "短均线上穿长均线 + 量能放大"

    @classmethod
    def config_schema(cls) -> type[BaseModel]:
        return TrendMAParams

    def generate_signals(self, as_of: date) -> SignalSet:
        codes = list(self.params.universe or self.loader.get_universe(as_of))
        signals: list[Signal] = []
        if not codes:
            return self._empty_set(as_of)

        # 抓取足够长度的数据来计算长均线
        lookback_start = as_of - timedelta(days=self.params.long_window * 3 + 10)
        panel = self.loader.get_kline(codes, lookback_start, as_of)
        if panel.empty:
            return self._empty_set(as_of)
        # pandas datetime/date columns: ensure date type
        panel["date"] = pd.to_datetime(panel["date"]).dt.date

        for code, group in panel.groupby("code", sort=False):
            sub = group.sort_values("date")
            if len(sub) < self.params.long_window:
                continue
            close = sub["close"].astype(float).reset_index(drop=True)
            volume = sub["volume"].astype(float).reset_index(drop=True)
            ma_short = t.ma(close, self.params.short_window).iloc[-1]
            ma_long = t.ma(close, self.params.long_window).iloc[-1]
            ma_short_prev = t.ma(close, self.params.short_window).iloc[-2]
            ma_long_prev = t.ma(close, self.params.long_window).iloc[-2]
            vr = t.volume_ratio(volume, self.params.short_window).iloc[-1]
            if pd.isna(ma_short) or pd.isna(ma_long) or pd.isna(vr):
                continue

            # 金叉：前一日短均线 <= 长均线，今日短均线 > 长均线
            golden_cross = ma_short_prev <= ma_long_prev and ma_short > ma_long
            volume_breakout = vr >= self.params.vol_filter

            if golden_cross and volume_breakout:
                # score: 量比越大、均线发散越大分数越高
                gap = (ma_short - ma_long) / ma_long
                score = float(min(100.0, 50 + 25 * gap * 100 + 10 * (vr - 1)))
                signals.append(
                    Signal(
                        code=code,
                        action="buy",
                        score=max(0.0, min(100.0, score)),
                        reason={
                            "ma_short": float(ma_short),
                            "ma_long": float(ma_long),
                            "vol_ratio": float(vr),
                            "gap_pct": float(gap),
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
            f"{signal.code}: MA{self.params.short_window}={r['ma_short']:.2f} "
            f"上穿 MA{self.params.long_window}={r['ma_long']:.2f}，"
            f"量比 {r['vol_ratio']:.2f}"
        )

    def _empty_set(self, as_of: date) -> SignalSet:
        return SignalSet(
            strategy_name=self.name,
            strategy_version=self.version,
            as_of=as_of,
            signals=[],
            params_hash=self.params_hash(),
        )


__all__ = ["TrendMA", "TrendMAParams"]
