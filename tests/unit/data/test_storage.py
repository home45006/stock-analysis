"""单元测试：storage 落盘工具。"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pandas as pd
import pyarrow.parquet as pq
import pytest

from src.data.schemas import KLINE_DAILY_QFQ
from src.data.storage import atomic_write_parquet, write_full, write_partitioned, write_upsert
from src.exceptions import StorageError


def _kline_row(**override: object) -> dict[str, object]:
    base: dict[str, object] = {
        "date": date(2025, 5, 9),
        "code": "600519",
        "open": 1700.0,
        "high": 1720.0,
        "low": 1695.0,
        "close": 1715.0,
        "volume": 1_000_000,
        "amount": 1_715_000_000.0,
        "turnover": 0.01,
        "pct_change": 0.012,
        "is_trading": 1,
    }
    base.update(override)
    return base


def test_write_full_creates_parquet(tmp_path: Path) -> None:
    df = pd.DataFrame([_kline_row()])
    dest = tmp_path / "out.parquet"
    n = write_full(df, KLINE_DAILY_QFQ, dest)
    assert n == 1
    assert dest.exists()
    table = pq.read_table(dest)
    assert table.num_rows == 1
    assert table.schema == KLINE_DAILY_QFQ.schema


def test_write_full_rejects_missing_columns(tmp_path: Path) -> None:
    df = pd.DataFrame([{"date": date(2025, 5, 9), "code": "600519"}])
    with pytest.raises(StorageError):
        write_full(df, KLINE_DAILY_QFQ, tmp_path / "x.parquet")


def test_atomic_write_does_not_leave_tmp(tmp_path: Path) -> None:
    df = pd.DataFrame([_kline_row()])
    dest = tmp_path / "atom.parquet"
    table = pq.read_table(dest) if dest.exists() else None  # noqa: F841
    from src.data.schemas import cast_to_schema

    atomic_write_parquet(cast_to_schema(df, KLINE_DAILY_QFQ), dest)
    leftovers = list(tmp_path.glob("*.tmp"))
    assert leftovers == []


def test_write_upsert_dedupes_by_pk(tmp_path: Path) -> None:
    dest = tmp_path / "k.parquet"
    write_upsert(pd.DataFrame([_kline_row()]), KLINE_DAILY_QFQ, dest)
    # 同 PK 不同 close
    write_upsert(pd.DataFrame([_kline_row(close=2000.0)]), KLINE_DAILY_QFQ, dest)
    df = pd.read_parquet(dest)
    assert len(df) == 1
    assert df["close"].iloc[0] == 2000.0


def test_write_partitioned_creates_one_file_per_date(tmp_path: Path) -> None:
    df = pd.DataFrame(
        [
            _kline_row(date=date(2025, 5, 9)),
            _kline_row(date=date(2025, 5, 12)),
            _kline_row(date=date(2025, 5, 12), code="000001"),
        ]
    )
    write_partitioned(df, KLINE_DAILY_QFQ, tmp_path)
    files = sorted(tmp_path.glob("date=*/data.parquet"))
    assert len(files) == 2
    # 跨调用累加（增量场景）
    df2 = pd.DataFrame([_kline_row(date=date(2025, 5, 12), code="000002")])
    write_partitioned(df2, KLINE_DAILY_QFQ, tmp_path)
    df_all = pd.concat(pd.read_parquet(f) for f in tmp_path.glob("date=*/data.parquet"))
    assert len(df_all) == 4
