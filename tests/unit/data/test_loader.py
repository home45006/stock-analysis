"""端到端测试：写盘 -> Loader 查询。"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from src.data.loader import Loader
from src.data.schemas import KLINE_DAILY_QFQ, STOCK_BASIC, TRADING_CALENDAR, cast_to_schema
from src.data.storage import atomic_write_parquet, write_full, write_partitioned
from src.settings import DataPathsConfig


@pytest.fixture
def loader(tmp_path: Path) -> Loader:
    paths = DataPathsConfig(root_path=tmp_path)
    paths.ensure()
    return Loader(paths=paths)


def _seed_kline(loader: Loader) -> None:
    rows = []
    for d in [date(2025, 5, 9), date(2025, 5, 12)]:
        for code in ["600519", "000001"]:
            rows.append(
                {
                    "date": d,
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
                }
            )
    df = pd.DataFrame(rows)
    write_partitioned(df, KLINE_DAILY_QFQ, loader.paths.processed / KLINE_DAILY_QFQ.name)


def test_get_kline_basic(loader: Loader) -> None:
    _seed_kline(loader)
    df = loader.get_kline(["600519"], "2025-05-01", "2025-05-31")
    assert len(df) == 2
    assert (df["code"] == "600519").all()


def test_get_kline_returns_empty_when_no_data(loader: Loader) -> None:
    df = loader.get_kline(["600519"], "2025-05-01", "2025-05-31")
    assert df.empty
    assert "code" in df.columns


def test_get_kline_raises_on_inverted_range(loader: Loader) -> None:
    with pytest.raises(ValueError):
        loader.get_kline(["600519"], "2025-05-31", "2025-05-01")


def test_get_kline_filters_by_date_range(loader: Loader) -> None:
    _seed_kline(loader)
    df = loader.get_kline(["600519", "000001"], "2025-05-09", "2025-05-09")
    assert len(df) == 2
    assert df["date"].nunique() == 1


def test_query_rejects_non_select(loader: Loader) -> None:
    from src.exceptions import LoaderError

    with pytest.raises(LoaderError):
        loader.query("DROP TABLE foo")


def test_get_universe_only_tradable(loader: Loader) -> None:
    df = pd.DataFrame(
        [
            {
                "code": "600519",
                "name": "贵州茅台",
                "exchange": "SH",
                "board": "main",
                "industry_l1": "食品饮料",
                "industry_l2": None,
                "industry_l3": None,
                "list_date": date(2001, 8, 27),
                "delist_date": None,
                "status": "normal",
                "total_share": 1_000_000_000,
                "float_share": 1_000_000_000,
            },
            {
                "code": "000003",
                "name": "已退市",
                "exchange": "SZ",
                "board": "main",
                "industry_l1": None,
                "industry_l2": None,
                "industry_l3": None,
                "list_date": date(1991, 1, 14),
                "delist_date": date(2002, 5, 9),
                "status": "delisted",
                "total_share": 100,
                "float_share": 100,
            },
        ]
    )
    write_full(df, STOCK_BASIC, loader.paths.processed / "stock_basic.parquet")
    universe = loader.get_universe("2025-05-09")
    assert "600519" in universe
    assert "000003" not in universe


def test_get_kline_uses_cache_on_repeated_call(loader: Loader) -> None:
    """同一 codes 反复调 get_kline 时，第二次不应再走 DuckDB。"""
    _seed_kline(loader)
    # 第一次：填充缓存
    df1 = loader.get_kline(["600519"], "2025-05-01", "2025-05-31")
    assert len(df1) == 2
    # 缓存存在
    cache_key = (frozenset(["600519"]), "qfq")
    assert cache_key in loader._kline_full_cache
    # 第二次：用不同窗口，结果仍然正确
    df2 = loader.get_kline(["600519"], "2025-05-09", "2025-05-09")
    assert len(df2) == 1
    assert df2["date"].iloc[0] == pd.Timestamp(date(2025, 5, 9))


def test_clear_cache(loader: Loader) -> None:
    _seed_kline(loader)
    loader.get_kline(["600519"], "2025-05-01", "2025-05-31")
    assert loader._kline_full_cache
    loader.clear_cache()
    assert loader._kline_full_cache == {}


def test_get_calendar(loader: Loader) -> None:
    df = pd.DataFrame(
        [
            {"date": date(2025, 5, 9), "is_open": 1},
            {"date": date(2025, 5, 10), "is_open": 0},
            {"date": date(2025, 5, 12), "is_open": 1},
        ]
    )
    atomic_write_parquet(
        cast_to_schema(df, TRADING_CALENDAR), loader.paths.processed / "calendar.parquet"
    )
    cal = loader.get_calendar("2025-05-01", "2025-05-31")
    assert cal == [date(2025, 5, 9), date(2025, 5, 12)]
