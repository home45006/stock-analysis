"""数据抓取层。

设计要点：

- ``Fetcher`` 是抽象基类，用于让上层与具体数据源解耦。
- 各数据源具体实现位于 ``src.data.fetchers/`` 子目录，本文件仅保留：
    * 抽象基类 ``Fetcher``
    * 限速器 ``TokenBucket``
    * 重试器 ``retry_with_backoff``
    * 工厂 ``default_fetcher``
- 关键符号会在文件末尾从 ``src.data.fetchers`` re-export，
  外部继续 ``from src.data.fetcher import AKShareFetcher`` 即可。
"""

from __future__ import annotations

import abc
import threading
import time
from collections.abc import Callable
from datetime import date
from typing import TYPE_CHECKING, TypeVar

import pandas as pd
from loguru import logger

from src.exceptions import FetcherError
from src.settings import FetcherConfig, get_settings

if TYPE_CHECKING:
    # 仅供静态分析工具识别 __all__ 里的 lazy re-export（运行时通过 __getattr__ 解析）
    from src.data.fetchers.akshare import AKShareFetcher
    from src.data.fetchers.fallback import FallbackFetcher
    from src.data.fetchers.tushare import TushareFetcher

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
# 工厂
# ---------------------------------------------------------------------------


def default_fetcher() -> Fetcher:
    """按 ``settings.fetcher.source_strategy`` 返回对应数据源。

    - ``akshare``  : 单源 AKShare（默认，零变更）
    - ``tushare``  : 单源 Tushare Pro（要求 token + 高 SLA 场景）
    - ``fallback`` : Tushare 主 + AKShare 备的双源容灾

    具体实现按需 import（避免循环 import 与无关依赖的 eager 加载）。
    """
    # 局部 import：避免本模块加载时反向引入 fetchers/*，下游脚本若直接 import
    # fetchers 子模块时不会触发循环 import。
    from src.data.fetchers.akshare import AKShareFetcher
    from src.data.fetchers.fallback import FallbackFetcher
    from src.data.fetchers.tushare import TushareFetcher
    from src.exceptions import ConfigError

    strategy = get_settings().fetcher.source_strategy
    if strategy == "akshare":
        return AKShareFetcher()
    if strategy == "tushare":
        return TushareFetcher()
    if strategy == "fallback":
        return FallbackFetcher(primary=TushareFetcher(), backup=AKShareFetcher())
    raise ConfigError(f"unknown fetcher.source_strategy: {strategy!r}")


# ---------------------------------------------------------------------------
# 模块级 __getattr__：按需 re-export 具体 Fetcher 实现（PEP 562）
# ---------------------------------------------------------------------------

# 这样既保持 ``from src.data.fetcher import AKShareFetcher`` 这种历史用法可用，
# 又不会在 fetcher.py 加载时立即加载 fetchers/* 子模块，从而彻底绕开循环 import。

_LAZY_EXPORTS = {
    "AKShareFetcher": ("src.data.fetchers.akshare", "AKShareFetcher"),
    "TushareFetcher": ("src.data.fetchers.tushare", "TushareFetcher"),
    "FallbackFetcher": ("src.data.fetchers.fallback", "FallbackFetcher"),
}


def __getattr__(name: str) -> object:
    if name in _LAZY_EXPORTS:
        import importlib

        mod_name, attr_name = _LAZY_EXPORTS[name]
        return getattr(importlib.import_module(mod_name), attr_name)
    raise AttributeError(f"module 'src.data.fetcher' has no attribute {name!r}")


__all__ = [
    "AKShareFetcher",
    "FallbackFetcher",
    "Fetcher",
    "TokenBucket",
    "TushareFetcher",
    "default_fetcher",
    "retry_with_backoff",
]
