"""增量更新调度。

职责：
- 维护 ``data/meta/last_update.json`` 元数据
- 调用 Fetcher 拉数 → Validator 校验 → Storage 落盘
- 失败的批次进 ``data/quarantine/``
- 支持断点续传（基于 last_update.json）
"""

from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pandas as pd
from loguru import logger

from src.data.fetcher import Fetcher
from src.data.schemas import (
    KLINE_DAILY_QFQ,
    STOCK_BASIC,
    TRADING_CALENDAR,
    cast_to_schema,
)
from src.data.storage import atomic_write_parquet, write_partitioned, write_upsert
from src.data.validator import validate
from src.exceptions import HardValidationError
from src.settings import DataPathsConfig, get_settings


class Updater:
    """数据更新调度。"""

    def __init__(
        self,
        fetcher: Fetcher,
        *,
        paths: DataPathsConfig | None = None,
    ) -> None:
        self.fetcher = fetcher
        self.paths = paths or get_settings().data
        self.paths.ensure()

    # ---------------------------------------------------------------
    # 元数据
    # ---------------------------------------------------------------

    @property
    def _meta_path(self) -> Path:
        return self.paths.meta / "last_update.json"

    def _read_meta(self) -> dict[str, Any]:
        if not self._meta_path.exists():
            return {}
        try:
            data = json.loads(self._meta_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            logger.warning("last_update.json 损坏，重置为空")
            return {}
        return data if isinstance(data, dict) else {}

    def _write_meta(self, meta: dict[str, Any]) -> None:
        self._meta_path.parent.mkdir(parents=True, exist_ok=True)
        self._meta_path.write_text(json.dumps(meta, indent=2, default=str), encoding="utf-8")

    def get_last_update(self, table: str, key: str = "_global") -> date | None:
        meta = self._read_meta()
        v = meta.get(table, {}).get(key)
        return pd.to_datetime(v).date() if v else None

    def set_last_update(self, table: str, value: date, key: str = "_global") -> None:
        meta = self._read_meta()
        meta.setdefault(table, {})[key] = value.isoformat()
        self._write_meta(meta)

    # ---------------------------------------------------------------
    # 隔离区
    # ---------------------------------------------------------------

    def _quarantine(self, df: pd.DataFrame, table: str, reason: str) -> None:
        if df.empty:
            return
        path = (
            self.paths.quarantine / table / f"{date.today().isoformat()}_{reason}.parquet"
        )
        path.parent.mkdir(parents=True, exist_ok=True)
        df.to_parquet(path, index=False)
        logger.error(
            "{} rows quarantined for table={} reason={} -> {}", len(df), table, reason, path
        )

    # ---------------------------------------------------------------
    # 行情
    # ---------------------------------------------------------------

    def update_kline(self, codes: list[str], start: date, end: date) -> int:
        """抓 + 校验 + 落盘指定 codes 的日线。返回成功写入行数。"""
        if start > end:
            raise ValueError(f"start ({start}) > end ({end})")
        rows_written = 0
        root = self.paths.processed / KLINE_DAILY_QFQ.name

        for code in codes:
            try:
                raw = self.fetcher.fetch_kline_daily(code, start, end, adjust="qfq")
            except Exception as exc:  # noqa: BLE001
                logger.error("fetch kline failed for {}: {}", code, exc)
                continue
            if raw.empty:
                logger.info("no data for {} in [{}, {}]", code, start, end)
                continue

            df = self._enrich_kline(raw, code)
            result = validate(df, schema_name=KLINE_DAILY_QFQ.name)
            if result.hard:
                self._quarantine(df, KLINE_DAILY_QFQ.name, f"hard_{code}")
                logger.error("hard validation failed for {}: {}", code, result.summary())
                continue
            if result.soft:
                logger.warning("soft validation: {}", result.summary())

            n = write_partitioned(df, KLINE_DAILY_QFQ, root)
            rows_written += n
            self.set_last_update(KLINE_DAILY_QFQ.name, end, key=code)
        return rows_written

    @staticmethod
    def _enrich_kline(df: pd.DataFrame, code: str) -> pd.DataFrame:
        """为 fetcher 返回的原始数据补齐 code、is_trading、缺失列。"""
        df = df.copy()
        df["code"] = code
        if "is_trading" not in df.columns:
            df["is_trading"] = (df.get("volume", 0) > 0).astype("int8")
        if "pct_change" not in df.columns and "close" in df.columns:
            df["pct_change"] = df["close"].pct_change().fillna(0.0)
        if "amount" not in df.columns:
            df["amount"] = 0.0
        if "turnover" not in df.columns:
            df["turnover"] = 0.0
        # dtype 收紧
        df["volume"] = df["volume"].astype("int64")
        df["is_trading"] = df["is_trading"].astype("int8")
        return df

    # ---------------------------------------------------------------
    # 全市场基础信息 / 日历
    # ---------------------------------------------------------------

    def update_stock_basic(self) -> int:
        try:
            raw = self.fetcher.fetch_stock_basic()
        except Exception as exc:  # noqa: BLE001
            logger.error("fetch stock_basic failed: {}", exc)
            return 0
        if raw.empty:
            return 0
        # 补齐文档要求字段（来不及实现的填默认值）
        for col, default in [
            ("exchange", ""),
            ("board", "main"),
            ("industry_l1", None),
            ("industry_l2", None),
            ("industry_l3", None),
            ("list_date", None),
            ("delist_date", None),
            ("status", "normal"),
            ("total_share", None),
            ("float_share", None),
        ]:
            if col not in raw.columns:
                raw[col] = default
        # 简易交易所推断
        raw["exchange"] = raw["code"].astype(str).map(_infer_exchange)
        path = self.paths.processed / "stock_basic.parquet"
        n = write_upsert(raw, STOCK_BASIC, path)
        self.set_last_update(STOCK_BASIC.name, date.today())
        return n

    def update_calendar(self, start: date, end: date) -> int:
        try:
            raw = self.fetcher.fetch_calendar(start, end)
        except Exception as exc:  # noqa: BLE001
            logger.error("fetch calendar failed: {}", exc)
            return 0
        if raw.empty:
            return 0
        path = self.paths.processed / "calendar.parquet"
        # 全量替换
        table = cast_to_schema(raw, TRADING_CALENDAR)
        atomic_write_parquet(table, path)
        self.set_last_update(TRADING_CALENDAR.name, end)
        return len(raw)

    # ---------------------------------------------------------------
    # 高层入口
    # ---------------------------------------------------------------

    def initial_load(self, *, since: date, codes: list[str] | None = None) -> dict[str, int]:
        """全量初始化：基础信息 + 日历 + 行情。"""
        end = date.today()
        results: dict[str, int] = {}
        results["stock_basic"] = self.update_stock_basic()
        results["calendar"] = self.update_calendar(since, end)
        if codes is None:
            codes = self._all_codes()
        if codes:
            results["kline"] = self.update_kline(codes, since, end)
        else:
            results["kline"] = 0
        return results

    def daily_increment(self, codes: list[str] | None = None) -> dict[str, int]:
        """每日增量：从上次更新的下一天开始拉到今天。"""
        if codes is None:
            codes = self._all_codes()
        end = date.today()
        results: dict[str, int] = {}
        last = self.get_last_update(KLINE_DAILY_QFQ.name) or end - timedelta(days=7)
        start = last + timedelta(days=1)
        if start > end:
            logger.info("nothing to update; last_update={}", last)
            results["kline"] = 0
            return results
        results["kline"] = self.update_kline(codes, start, end)
        results["calendar"] = self.update_calendar(start, end)
        return results

    def _all_codes(self) -> list[str]:
        path = self.paths.processed / "stock_basic.parquet"
        if not path.exists():
            return []
        df = pd.read_parquet(path)
        return df["code"].astype(str).tolist()  # type: ignore[no-any-return]


def _infer_exchange(code: str) -> str:
    if code.startswith("6"):
        return "SH"
    if code.startswith(("0", "3")):
        return "SZ"
    if code.startswith(("4", "8")):
        return "BJ"
    return ""


__all__ = ["Updater", "HardValidationError"]
