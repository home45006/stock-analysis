"""策略测试共享 fixtures。"""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest


def _generate_panel(
    codes: list[str],
    *,
    start: date,
    n_days: int,
    seed: int = 0,
) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    rows = []
    for code in codes:
        prices = 100 * np.exp(np.cumsum(rng.normal(0.0005, 0.015, n_days)))
        for i, p in enumerate(prices):
            d = start + timedelta(days=i)
            # 简化：跳过周末
            if d.weekday() >= 5:
                continue
            high = float(p) * (1 + abs(rng.normal(0, 0.005)))
            low = float(p) * (1 - abs(rng.normal(0, 0.005)))
            rows.append(
                {
                    "date": d,
                    "code": code,
                    "open": float(p) * (1 + rng.normal(0, 0.002)),
                    "high": max(high, float(p)),
                    "low": min(low, float(p)),
                    "close": float(p),
                    "volume": int(1_000_000 + rng.integers(-100_000, 200_000)),
                    "amount": float(p) * 1_000_000,
                    "turnover": 0.01,
                    "pct_change": 0.0,
                    "is_trading": 1,
                }
            )
    return pd.DataFrame(rows)


class MockLoader:
    """带可注入面板数据的 mock loader。"""

    def __init__(self, panel: pd.DataFrame, *, paths: Path | None = None) -> None:
        self._panel = panel
        self.paths = type("_P", (), {"processed": paths or Path("/tmp")})()

    def get_kline(
        self,
        codes: Any,
        start: Any,
        end: Any,
        *,
        adjust: str = "qfq",
        fields: list[str] | None = None,
    ) -> pd.DataFrame:
        if isinstance(codes, str):
            codes = [codes]
        s = pd.to_datetime(start).date()
        e = pd.to_datetime(end).date()
        df = self._panel[
            self._panel["code"].isin(codes)
            & (self._panel["date"] >= s)
            & (self._panel["date"] <= e)
        ].copy()
        return df

    def get_universe(self, as_of: Any, only_tradable: bool = True) -> list[str]:
        return list(self._panel["code"].unique())

    def get_calendar(self, *args: Any, **kwargs: Any) -> list[date]:
        return sorted(self._panel["date"].unique().tolist())


@pytest.fixture
def panel_3stock_200day() -> pd.DataFrame:
    return _generate_panel(
        ["600519", "000001", "000002"],
        start=date(2024, 1, 2),
        n_days=200,
    )


@pytest.fixture
def loader_3stock(panel_3stock_200day: pd.DataFrame) -> MockLoader:
    return MockLoader(panel_3stock_200day)
