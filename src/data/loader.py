"""统一数据查询接口。

按 ``docs/02_api/data-loader-api.md`` 实现。

设计要点：
- 唯一入口：所有数据访问走这里
- 只读：不提供任何写入方法
- 失败显式：找不到数据返回空 DataFrame，不抛异常；致命错误抛 ``LoaderError``
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date, datetime

import duckdb
import pandas as pd
from loguru import logger

from src.exceptions import LoaderError
from src.settings import DataPathsConfig, get_settings

DateLike = str | date | datetime


def _coerce_date(value: DateLike) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return pd.to_datetime(value).date()  # type: ignore[no-any-return]


def _coerce_codes(codes: str | Iterable[str]) -> list[str]:
    if isinstance(codes, str):
        return [codes]
    return list(codes)


class Loader:
    """数据加载器。所有方法都是只读，DuckDB 用作查询引擎。"""

    def __init__(self, paths: DataPathsConfig | None = None) -> None:
        self.paths = paths or get_settings().data
        self._con: duckdb.DuckDBPyConnection | None = None
        # 内存缓存：key=(frozenset(codes), adjust) -> 全量 DataFrame
        # 回测里反复用相同 codes 不同窗口调 get_kline 时，命中后只切片
        self._kline_full_cache: dict[tuple[frozenset[str], str], pd.DataFrame] = {}

    # ---------------------------------------------------------------
    # DuckDB lifecycle
    # ---------------------------------------------------------------

    @property
    def con(self) -> duckdb.DuckDBPyConnection:
        if self._con is None:
            cfg = get_settings().duckdb
            self._con = duckdb.connect(cfg.database_path)
            try:
                self._con.execute(f"SET threads = {cfg.threads}")
                self._con.execute(f"SET memory_limit = '{cfg.memory_limit}'")
            except duckdb.Error as exc:
                logger.warning("failed to apply duckdb pragmas: {}", exc)
        return self._con

    def close(self) -> None:
        if self._con is not None:
            self._con.close()
            self._con = None

    def __enter__(self) -> Loader:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    # ---------------------------------------------------------------
    # 内部辅助
    # ---------------------------------------------------------------

    def _read_parquet_glob(self, glob: str) -> pd.DataFrame:
        """读取一个 glob 路径的 parquet。文件不存在时返回空 DataFrame。"""
        from glob import glob as fglob

        matches = fglob(glob)
        if not matches:
            return pd.DataFrame()
        try:
            return self.con.execute(
                "SELECT * FROM read_parquet(?, union_by_name=true)", [matches]
            ).fetchdf()
        except duckdb.Error as exc:
            raise LoaderError(f"failed to read parquet from {glob}: {exc}") from exc

    # ---------------------------------------------------------------
    # 公开接口
    # ---------------------------------------------------------------

    def get_kline(
        self,
        codes: str | Iterable[str],
        start: DateLike,
        end: DateLike,
        *,
        adjust: str = "qfq",
        fields: list[str] | None = None,
    ) -> pd.DataFrame:
        """获取日线行情。

        Args:
            codes: 单只股票代码或代码列表
            start: 起始日期
            end: 结束日期（含）
            adjust: ``qfq`` / ``hfq`` / ``none``（v0.1 仅支持 qfq）
            fields: 指定字段子集；None 表示全部

        Returns:
            DataFrame，按 (date, code) 升序。

        Raises:
            ValueError: ``start > end``
            LoaderError: 数据读取失败
        """
        if adjust != "qfq":
            raise NotImplementedError("Phase 1 仅支持 qfq；hfq/none 在后续版本支持")
        s, e = _coerce_date(start), _coerce_date(end)
        if s > e:
            raise ValueError(f"start ({s}) > end ({e})")
        codes_list = _coerce_codes(codes)
        codes_key = frozenset(codes_list)
        cache_key = (codes_key, adjust)

        # 命中内存缓存：直接二分切片，不再走 DuckDB
        full = self._kline_full_cache.get(cache_key)
        if full is None:
            glob_path = str(
                self.paths.processed / "kline_daily_qfq" / "date=*" / "data.parquet"
            )
            from glob import glob as fglob

            files = fglob(glob_path)
            if not files:
                return pd.DataFrame(
                    columns=[
                        "date",
                        "code",
                        "open",
                        "high",
                        "low",
                        "close",
                        "volume",
                        "amount",
                        "turnover",
                        "pct_change",
                        "is_trading",
                    ]
                )

            try:
                full = self.con.execute(
                    """
                    SELECT * FROM read_parquet(?, union_by_name=true)
                    WHERE code IN (SELECT UNNEST(?))
                    ORDER BY date, code
                    """,
                    [files, codes_list],
                ).fetchdf()
            except duckdb.Error as exc:
                raise LoaderError(f"get_kline failed: {exc}") from exc

            # 把 date 列提前转成 datetime64[ns]，方便后续向量化切片
            if not full.empty:
                full["date"] = pd.to_datetime(full["date"])
            self._kline_full_cache[cache_key] = full

        if full.empty:
            return full.copy()

        s_ts = pd.Timestamp(s)
        e_ts = pd.Timestamp(e)
        mask = (full["date"] >= s_ts) & (full["date"] <= e_ts)
        df = full.loc[mask].reset_index(drop=True)
        if fields:
            keep = [c for c in fields if c in df.columns]
            df = df.loc[:, keep]
        return df

    def clear_cache(self) -> None:
        """清空 Loader 的内存缓存。"""
        self._kline_full_cache.clear()

    def get_universe(
        self,
        as_of: DateLike,
        *,
        only_tradable: bool = True,
    ) -> list[str]:
        """获取指定日期的可交易股票池。"""
        path = self.paths.processed / "stock_basic.parquet"
        if not path.exists():
            return []
        df = pd.read_parquet(path)
        if only_tradable:
            d = pd.Timestamp(_coerce_date(as_of))
            df = df[df.get("status", "normal") == "normal"]
            if "list_date" in df.columns:
                df = df[pd.to_datetime(df["list_date"], errors="coerce") <= d]
            if "delist_date" in df.columns:
                delist = pd.to_datetime(df["delist_date"], errors="coerce")
                mask = delist.isna() | (delist >= d)
                df = df[mask]
        return df["code"].astype(str).tolist()  # type: ignore[no-any-return]

    def get_calendar(self, start: DateLike, end: DateLike) -> list[date]:
        """返回区间内交易日列表（已剔除非交易日）。"""
        path = self.paths.processed / "calendar.parquet"
        if not path.exists():
            return []
        s, e = _coerce_date(start), _coerce_date(end)
        df = pd.read_parquet(path)
        df["date"] = pd.to_datetime(df["date"]).dt.date
        df = df[(df["date"] >= s) & (df["date"] <= e)]
        if "is_open" in df.columns:
            df = df[df["is_open"] == 1]
        return sorted(df["date"].tolist())

    def get_factors(
        self,
        as_of: DateLike,
        *,
        codes: list[str] | None = None,
        factor_names: list[str] | None = None,
    ) -> pd.DataFrame:
        """获取截面因子。"""
        d = _coerce_date(as_of)
        path = self.paths.processed / "factors_daily" / f"date={d}" / "data.parquet"
        if not path.exists():
            return pd.DataFrame()
        df = pd.read_parquet(path)
        if codes:
            df = df[df["code"].isin(codes)]
        if factor_names:
            keep = ["code", *[c for c in factor_names if c in df.columns]]
            df = df.loc[:, keep]
        return df.set_index("code") if "code" in df.columns else df

    def get_financial(
        self,
        codes: str | Iterable[str],
        *,
        period: str | None = None,
        as_of: DateLike | None = None,
    ) -> pd.DataFrame:
        """获取财务报表。``as_of`` 用于回测时避免未来函数。"""
        path = self.paths.processed / "financial.parquet"
        if not path.exists():
            return pd.DataFrame()
        df = pd.read_parquet(path)
        codes_list = _coerce_codes(codes)
        df = df[df["code"].isin(codes_list)]
        if period:
            df = df[df["period"] == period]
        if as_of is not None and "ann_date" in df.columns:
            d = _coerce_date(as_of)
            df = df[pd.to_datetime(df["ann_date"]).dt.date <= d]
        return df.reset_index(drop=True)

    def query(self, sql: str, params: dict[str, object] | None = None) -> pd.DataFrame:
        """SQL 透传逃生舱，仅支持 SELECT。"""
        sql_stripped = sql.strip().lstrip("(").lstrip().lower()
        if not sql_stripped.startswith(("select", "with")):
            raise LoaderError("loader.query 只支持 SELECT/WITH")
        try:
            if params:
                return self.con.execute(sql, params).fetchdf()
            return self.con.execute(sql).fetchdf()
        except duckdb.Error as exc:
            raise LoaderError(f"query failed: {exc}") from exc


# ---------------------------------------------------------------------------
# 模块级便捷函数
# ---------------------------------------------------------------------------


_default_loader: Loader | None = None


def get_loader() -> Loader:
    """返回模块级默认 Loader。"""
    global _default_loader
    if _default_loader is None:
        _default_loader = Loader()
    return _default_loader


__all__ = ["Loader", "get_loader"]
