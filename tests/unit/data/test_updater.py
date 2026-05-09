"""单元测试：Updater 用 mock fetcher 做端到端流程。"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pandas as pd

from src.data.fetcher import Fetcher
from src.data.updater import Updater
from src.settings import DataPathsConfig, FetcherConfig


class MockFetcher(Fetcher):
    """直接返回内存中预置的数据，不走限速/重试。"""

    def __init__(
        self,
        kline: pd.DataFrame | None = None,
        basic: pd.DataFrame | None = None,
        calendar: pd.DataFrame | None = None,
    ) -> None:
        super().__init__(config=FetcherConfig(rate_limit_per_sec=1000))
        self._kline = kline
        self._basic = basic
        self._calendar = calendar

    def fetch_kline_daily(
        self, code: str, start: date, end: date, *, adjust: str = "qfq"
    ) -> pd.DataFrame:
        if self._kline is None:
            return pd.DataFrame()
        return self._kline[self._kline["code"] == code].copy()

    def fetch_stock_basic(self) -> pd.DataFrame:
        return self._basic if self._basic is not None else pd.DataFrame()

    def fetch_calendar(self, start: date, end: date) -> pd.DataFrame:
        return self._calendar if self._calendar is not None else pd.DataFrame()

    def fetch_financial_report(self, code: str) -> pd.DataFrame:  # pragma: no cover
        return pd.DataFrame()

    def fetch_north_money(self, start: date, end: date) -> pd.DataFrame:  # pragma: no cover
        return pd.DataFrame()

    def fetch_dragon_tiger(self, start: date, end: date) -> pd.DataFrame:  # pragma: no cover
        return pd.DataFrame()


def _make_kline(code: str = "600519") -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "date": date(2025, 5, 9),
                "code": code,
                "open": 100.0,
                "high": 105.0,
                "low": 99.0,
                "close": 104.0,
                "volume": 1_000_000,
                "amount": 1_040_000_000.0,
                "turnover": 0.01,
                "pct_change": 0.04,
                "is_trading": 1,
            },
            {
                "date": date(2025, 5, 12),
                "code": code,
                "open": 104.0,
                "high": 108.0,
                "low": 103.0,
                "close": 107.0,
                "volume": 1_500_000,
                "amount": 1_605_000_000.0,
                "turnover": 0.015,
                "pct_change": 0.029,
                "is_trading": 1,
            },
        ]
    )


def _paths(tmp_path: Path) -> DataPathsConfig:
    p = DataPathsConfig(root_path=tmp_path)
    p.ensure()
    return p


def test_update_kline_writes_partitioned(tmp_path: Path) -> None:
    fetcher = MockFetcher(kline=_make_kline())
    updater = Updater(fetcher, paths=_paths(tmp_path))
    n = updater.update_kline(["600519"], date(2025, 5, 1), date(2025, 5, 31))
    assert n == 2
    files = list((tmp_path / "processed" / "kline_daily_qfq").glob("date=*/data.parquet"))
    assert len(files) == 2


def test_update_kline_quarantines_hard_violations(tmp_path: Path) -> None:
    bad = _make_kline().copy()
    bad.loc[0, "high"] = 1  # 触发 K4
    fetcher = MockFetcher(kline=bad)
    updater = Updater(fetcher, paths=_paths(tmp_path))
    updater.update_kline(["600519"], date(2025, 5, 1), date(2025, 5, 31))
    quarantine = list((tmp_path / "quarantine" / "kline_daily_qfq").glob("*.parquet"))
    assert quarantine, "expected quarantined file"


def test_meta_last_update_persisted(tmp_path: Path) -> None:
    fetcher = MockFetcher(kline=_make_kline())
    updater = Updater(fetcher, paths=_paths(tmp_path))
    updater.update_kline(["600519"], date(2025, 5, 1), date(2025, 5, 31))
    last = updater.get_last_update("kline_daily_qfq", key="600519")
    assert last == date(2025, 5, 31)


def test_initial_load_with_no_basic_no_kline(tmp_path: Path) -> None:
    """无 stock_basic 数据且不传 codes 时，kline 应为 0。"""
    fetcher = MockFetcher()
    updater = Updater(fetcher, paths=_paths(tmp_path))
    results = updater.initial_load(since=date(2025, 5, 1))
    assert results["stock_basic"] == 0
    assert results["kline"] == 0
