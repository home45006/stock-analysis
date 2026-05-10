"""行业轮动策略：选最近 N 日动量最强的行业里的标的。

此处用一个简化逻辑：
1. 对每只股票算近 N 日累计收益
2. 按行业分组取行业内表现最好的 top_k
3. 为表现强势的行业内股票打分

行业字段来源 ``stock_basic``，如果数据缺失则降级为按 universe 全局动量打分。
"""

from __future__ import annotations

from datetime import date, timedelta

import pandas as pd
from pydantic import BaseModel, Field

from src.strategies.base import Signal, SignalSet, Strategy


class IndustryRotationParams(BaseModel):
    momentum_window: int = Field(20, ge=5, le=120)
    top_k_per_industry: int = Field(3, ge=1, le=20)
    min_momentum: float = Field(0.0, description="最低累计收益阈值（小数）")
    universe: list[str] | None = None


class IndustryRotation(Strategy):
    name = "industry_rotation"
    version = "0.1.0"
    description = "行业动量轮动：取行业内动量最强 N 只"

    @classmethod
    def config_schema(cls) -> type[BaseModel]:
        return IndustryRotationParams

    def generate_signals(self, as_of: date) -> SignalSet:
        codes = list(self.params.universe or self.loader.get_universe(as_of))
        if not codes:
            return self._empty(as_of)

        panel = self.loader.get_kline(
            codes, as_of - timedelta(days=self.params.momentum_window * 2 + 10), as_of
        )
        if panel.empty:
            return self._empty(as_of)
        panel["date"] = pd.to_datetime(panel["date"]).dt.date

        # 计算每只股票的动量
        rows: list[dict[str, object]] = []
        mw = self.params.momentum_window
        for code, group in panel.groupby("code", sort=False):
            if len(group) < mw + 1:
                continue
            close = group["close"].to_numpy()
            momentum = float(close[-1] / close[-mw - 1] - 1)
            rows.append({"code": code, "momentum": momentum})

        if not rows:
            return self._empty(as_of)
        momentum_df = pd.DataFrame(rows)

        # 拿行业映射；缺失则全部归为 "_all"
        industry_map = self._industry_map(codes)
        momentum_df["industry"] = momentum_df["code"].map(industry_map).fillna("_all")

        signals: list[Signal] = []
        for industry, group in momentum_df.groupby("industry"):
            ranked = group[group["momentum"] >= self.params.min_momentum].nlargest(
                self.params.top_k_per_industry, "momentum"
            )
            for _, row in ranked.iterrows():
                m = float(row["momentum"])
                signals.append(
                    Signal(
                        code=str(row["code"]),
                        action="buy",
                        score=float(min(100.0, 50 + m * 100)),
                        reason={
                            "momentum": m,
                            "industry": str(industry),
                            "window": self.params.momentum_window,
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
            f"{signal.code}: 行业 [{r['industry']}] 动量 "
            f"{r['momentum']:.1%}（{r['window']}日）"
        )

    _industry_cache: dict[str, str] | None = None

    def _industry_map(self, codes: list[str]) -> dict[str, str]:
        if self._industry_cache is not None:
            return self._industry_cache
        try:
            path = self.loader.paths.processed / "stock_basic.parquet"
            if not path.exists():
                self._industry_cache = {}
                return self._industry_cache
            df = pd.read_parquet(path, columns=["code", "industry_l1"])
            self._industry_cache = {
                str(r["code"]): str(r.get("industry_l1") or "_all") for _, r in df.iterrows()
            }
            return self._industry_cache
        except Exception:  # pragma: no cover - 数据缺失时降级
            self._industry_cache = {}
            return self._industry_cache

    def _empty(self, as_of: date) -> SignalSet:
        return SignalSet(
            strategy_name=self.name,
            strategy_version=self.version,
            as_of=as_of,
            signals=[],
            params_hash=self.params_hash(),
        )


__all__ = ["IndustryRotation", "IndustryRotationParams"]
