"""Parquet 落盘工具。

设计要点：

- **schema 强校验**：写入前调用 ``cast_to_schema``，schema 不一致直接抛错
- **原子写**：先写到 ``*.tmp``，再 ``os.replace`` 到目标文件，避免读到半成品
- **去重**：``write_parquet_partitioned`` 按主键合并旧数据
"""

from __future__ import annotations

import os
import uuid
from collections.abc import Iterable
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
from loguru import logger

from src.data.schemas import TableSchema, cast_to_schema
from src.exceptions import StorageError


def atomic_write_parquet(table: pa.Table, dest: Path) -> None:
    """以 ``*.tmp`` + ``os.replace`` 的方式原子写入 parquet 文件。"""
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + f".{uuid.uuid4().hex}.tmp")
    try:
        pq.write_table(table, tmp, compression="snappy")  # type: ignore[no-untyped-call]
        os.replace(tmp, dest)
    except Exception:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass
        raise


def _read_existing(path: Path) -> pd.DataFrame | None:
    if not path.exists():
        return None
    try:
        return pd.read_parquet(path)
    except Exception as exc:  # noqa: BLE001
        raise StorageError(f"failed to read existing parquet {path}: {exc}") from exc


def write_full(df: pd.DataFrame, schema: TableSchema, dest: Path) -> int:
    """全量写：直接覆盖目标文件。返回写入行数。"""
    table = cast_to_schema(df, schema)
    atomic_write_parquet(table, dest)
    logger.info("wrote {} rows -> {}", len(df), dest)
    return len(df)


def write_upsert(
    df: pd.DataFrame,
    schema: TableSchema,
    dest: Path,
    *,
    pk: Iterable[str] | None = None,
) -> int:
    """upsert：用主键合并已有数据，新数据覆盖旧数据。

    适用于 stock_basic 这类小全量表，或单文件 kline。
    """
    keys = list(pk) if pk else list(schema.primary_key)
    if not keys:
        raise StorageError(f"{schema.name} has no primary key, can't upsert")
    existing = _read_existing(dest)
    if existing is not None and not existing.empty:
        existing_aligned = existing.loc[:, [c for c in schema.columns if c in existing.columns]]
        merged = pd.concat([existing_aligned, df], ignore_index=True)
        merged = merged.drop_duplicates(subset=keys, keep="last")
    else:
        merged = df.copy()
    return write_full(merged, schema, dest)


def write_partitioned(
    df: pd.DataFrame,
    schema: TableSchema,
    root: Path,
) -> int:
    """按 ``schema.partition_cols`` 分区写入。

    每个分区一个文件：``{root}/{col}={value}/data.parquet``。
    分区内用主键去重（同分区已有数据合并）。
    """
    if not schema.partition_cols:
        raise StorageError(f"{schema.name} 未声明 partition_cols，不能分区写")
    total = 0
    for keys, group in df.groupby(list(schema.partition_cols), dropna=False, sort=False):
        keys_tuple = keys if isinstance(keys, tuple) else (keys,)
        parts = [
            f"{col}={value}" for col, value in zip(schema.partition_cols, keys_tuple, strict=True)
        ]
        target = root.joinpath(*parts) / "data.parquet"
        total += write_upsert(group, schema, target)
    return total


__all__ = [
    "atomic_write_parquet",
    "write_full",
    "write_partitioned",
    "write_upsert",
]
