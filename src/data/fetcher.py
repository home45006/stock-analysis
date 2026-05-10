"""数据抓取层。

设计要点：

- ``Fetcher`` 是抽象基类，用于让上层与具体数据源解耦。
- ``AKShareFetcher`` 是默认实现，但 akshare 是按需 import，
  即便环境里没装 akshare，import 本模块也不会报错（仅在
  实例化 ``AKShareFetcher`` 时抛错）。
- 限速器 ``TokenBucket`` 和重试器 ``retry_with_backoff`` 与具体数据源解耦，
  方便切换到 Tushare 等其他数据源。
"""

from __future__ import annotations

import abc
import threading
import time
from collections.abc import Callable
from datetime import date
from typing import TypeVar

import pandas as pd
from loguru import logger

from src.exceptions import FetcherError, FetcherRateLimitError
from src.settings import FetcherConfig, get_settings

T = TypeVar("T")


# ---------------------------------------------------------------------------
# 限速器
# ---------------------------------------------------------------------------


class TokenBucket:
    """简单的令牌桶限速器。

    构造参数：
        rate: 每秒补充的令牌数（也就是 QPS 上限）
        capacity: 桶容量，None 时等于 rate（即不允许长时间空闲后突发）

    线程安全。``acquire()`` 阻塞至拿到一个令牌。
    """

    def __init__(
        self,
        rate: float,
        capacity: float | None = None,
        *,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        if rate <= 0:
            raise ValueError("rate must be > 0")
        self.rate = rate
        self.capacity = capacity if capacity is not None else rate
        self._tokens = self.capacity
        self._last = clock()
        self._lock = threading.Lock()
        self._clock = clock
        self._sleep = sleep

    def _refill(self) -> None:
        now = self._clock()
        elapsed = now - self._last
        if elapsed > 0:
            self._tokens = min(self.capacity, self._tokens + elapsed * self.rate)
            self._last = now

    def acquire(self, tokens: float = 1.0) -> None:
        """阻塞直到取到 ``tokens`` 个令牌。"""
        if tokens > self.capacity:
            raise ValueError(f"requested tokens {tokens} > capacity {self.capacity}")
        # 加一个微小容差，避免浮点累计误差造成"看似 1.0 - 1.0 应等 0 但有残留"导致死循环
        eps = 1e-9
        while True:
            with self._lock:
                self._refill()
                if self._tokens + eps >= tokens:
                    self._tokens = max(0.0, self._tokens - tokens)
                    return
                deficit = tokens - self._tokens
                wait = deficit / self.rate
            self._sleep(max(wait, 1e-6))


# ---------------------------------------------------------------------------
# 重试器
# ---------------------------------------------------------------------------


def retry_with_backoff(
    func: Callable[[], T],
    *,
    retries: int,
    backoff: float,
    sleep: Callable[[float], None] = time.sleep,
    on_exceptions: tuple[type[BaseException], ...] = (Exception,),
    label: str = "call",
) -> T:
    """指数退避重试。

    第 i 次失败后等待 ``backoff ** i`` 秒（i 从 1 开始）。
    重试 ``retries`` 次后仍失败则把最后一个异常重新抛出。
    """
    attempts = 0
    last_exc: BaseException | None = None
    while attempts <= retries:
        try:
            return func()
        except on_exceptions as exc:  # noqa: BLE001
            last_exc = exc
            attempts += 1
            if attempts > retries:
                break
            wait = backoff**attempts
            logger.warning(
                "{} failed (attempt {}/{}): {}. retrying in {:.1f}s",
                label,
                attempts,
                retries,
                exc,
                wait,
            )
            sleep(wait)
    assert last_exc is not None
    raise FetcherError(f"{label} failed after {retries} retries: {last_exc}") from last_exc


# ---------------------------------------------------------------------------
# Fetcher 抽象基类
# ---------------------------------------------------------------------------


class Fetcher(abc.ABC):
    """所有具体数据源都应实现此接口。"""

    def __init__(self, *, config: FetcherConfig | None = None) -> None:
        self.config = config or get_settings().fetcher
        self._bucket = TokenBucket(self.config.rate_limit_per_sec)

    # 子类只要实现以下抓取方法 ---------------------------------------------
    @abc.abstractmethod
    def fetch_kline_daily(
        self, code: str, start: date, end: date, *, adjust: str = "qfq"
    ) -> pd.DataFrame: ...

    @abc.abstractmethod
    def fetch_stock_basic(self) -> pd.DataFrame: ...

    @abc.abstractmethod
    def fetch_calendar(self, start: date, end: date) -> pd.DataFrame: ...

    @abc.abstractmethod
    def fetch_financial_report(self, code: str) -> pd.DataFrame: ...

    @abc.abstractmethod
    def fetch_north_money(self, start: date, end: date) -> pd.DataFrame: ...

    @abc.abstractmethod
    def fetch_dragon_tiger(self, start: date, end: date) -> pd.DataFrame: ...

    # 通用工具 -------------------------------------------------------------
    def _call(self, label: str, fn: Callable[[], T]) -> T:
        """带限速 + 重试地调用一次外部接口。"""
        self._bucket.acquire()
        return retry_with_backoff(
            fn,
            retries=self.config.retry_max,
            backoff=self.config.retry_backoff,
            label=label,
            on_exceptions=(Exception,),
        )


# ---------------------------------------------------------------------------
# AKShare 实现（按需 import）
# ---------------------------------------------------------------------------


def _normalize_kline(df: pd.DataFrame) -> pd.DataFrame:
    """把 AKShare 返回的中文列名映射到项目字段。

    AKShare ``stock_zh_a_hist`` 列：日期 / 股票代码 / 开盘 / 收盘 / 最高 / 最低
    / 成交量 / 成交额 / 振幅 / 涨跌幅 / 涨跌额 / 换手率
    """
    if df.empty:
        return pd.DataFrame(
            columns=[
                "date",
                "open",
                "high",
                "low",
                "close",
                "volume",
                "amount",
                "turnover",
                "pct_change",
            ]
        )
    rename = {
        "日期": "date",
        "股票代码": "code",
        "开盘": "open",
        "收盘": "close",
        "最高": "high",
        "最低": "low",
        "成交量": "volume",
        "成交额": "amount",
        "换手率": "turnover",
        "涨跌幅": "pct_change",
    }
    df = df.rename(columns=rename)
    keep = [c for c in rename.values() if c in df.columns]
    df = df.loc[:, keep].copy()
    if "date" in df.columns:
        df["date"] = pd.to_datetime(df["date"]).dt.date
    if "volume" in df.columns:
        df["volume"] = df["volume"].astype("int64")
    if "turnover" in df.columns:
        df["turnover"] = df["turnover"].astype(float) / 100.0  # AKShare 单位是 %
    if "pct_change" in df.columns:
        df["pct_change"] = df["pct_change"].astype(float) / 100.0
    return df


class AKShareFetcher(Fetcher):
    """AKShare 数据源实现。

    akshare 在第一次方法调用时才 import；构造函数立刻 import 是为了快速失败。
    """

    def __init__(self, *, config: FetcherConfig | None = None) -> None:
        super().__init__(config=config)
        try:
            import akshare as ak
        except ImportError as exc:  # pragma: no cover - 环境相关
            raise FetcherError(
                "akshare not installed; run `uv add akshare` or use a different Fetcher"
            ) from exc
        self._ak = ak

    def fetch_kline_daily(
        self,
        code: str,
        start: date,
        end: date,
        *,
        adjust: str = "qfq",
    ) -> pd.DataFrame:
        if start > end:
            raise ValueError(f"start ({start}) > end ({end})")
        ak_adjust = "" if adjust == "none" else adjust

        def _do() -> pd.DataFrame:
            try:
                return self._ak.stock_zh_a_hist(
                    symbol=code,
                    period="daily",
                    start_date=start.strftime("%Y%m%d"),
                    end_date=end.strftime("%Y%m%d"),
                    adjust=ak_adjust,
                )
            except Exception as exc:
                msg = str(exc).lower()
                if "rate" in msg or "limit" in msg or "frequent" in msg:
                    raise FetcherRateLimitError(str(exc)) from exc
                raise

        df = self._call(f"kline[{code}]", _do)
        df = _normalize_kline(df)
        df["code"] = code
        return df

    def fetch_stock_basic(self) -> pd.DataFrame:
        def _do() -> pd.DataFrame:
            return self._ak.stock_info_a_code_name()

        df = self._call("stock_basic", _do)
        if df.empty:
            return pd.DataFrame(columns=["code", "name"])
        return df.rename(columns={"code": "code", "name": "name"}).copy()

    def fetch_calendar(self, start: date, end: date) -> pd.DataFrame:
        def _do() -> pd.DataFrame:
            return self._ak.tool_trade_date_hist_sina()

        df = self._call("calendar", _do)
        if df.empty:
            return pd.DataFrame(columns=["date", "is_open"])
        df = df.rename(columns={"trade_date": "date"}).copy()
        df["date"] = pd.to_datetime(df["date"]).dt.date
        df = df[(df["date"] >= start) & (df["date"] <= end)]
        df["is_open"] = 1
        return df

    def fetch_financial_report(self, code: str) -> pd.DataFrame:
        # AKShare 的财务接口分散，这里只做最小骨架；真实集成放到 1.14 任务
        def _do() -> pd.DataFrame:
            return self._ak.stock_financial_abstract(symbol=code)

        return self._call(f"financial[{code}]", _do)

    def fetch_north_money(self, start: date, end: date) -> pd.DataFrame:  # noqa: ARG002
        def _do() -> pd.DataFrame:
            return self._ak.stock_hsgt_hist_em(symbol="北向资金")

        df = self._call("north_money", _do)
        if df.empty:
            return pd.DataFrame()
        df = df.rename(columns={"日期": "date"})
        if "date" in df.columns:
            df["date"] = pd.to_datetime(df["date"]).dt.date
            df = df[(df["date"] >= start) & (df["date"] <= end)]
        return df

    def fetch_dragon_tiger(self, start: date, end: date) -> pd.DataFrame:
        def _do() -> pd.DataFrame:
            return self._ak.stock_lhb_detail_em(
                start_date=start.strftime("%Y%m%d"),
                end_date=end.strftime("%Y%m%d"),
            )

        df = self._call("dragon_tiger", _do)
        return df


# ---------------------------------------------------------------------------
# 工厂
# ---------------------------------------------------------------------------


def default_fetcher() -> Fetcher:
    """返回项目默认数据源（AKShare）。"""
    return AKShareFetcher()


__all__ = [
    "AKShareFetcher",
    "Fetcher",
    "TokenBucket",
    "default_fetcher",
    "retry_with_backoff",
]
