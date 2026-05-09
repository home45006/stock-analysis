"""单元测试：限速器 + 重试器。"""

from __future__ import annotations

from collections.abc import Callable

import pytest

from src.data.fetcher import TokenBucket, retry_with_backoff
from src.exceptions import FetcherError


class FakeClock:
    def __init__(self) -> None:
        self.t = 0.0
        self.sleep_log: list[float] = []

    def now(self) -> float:
        return self.t

    def sleep(self, seconds: float) -> None:
        self.sleep_log.append(seconds)
        self.t += seconds


def test_token_bucket_blocks_when_empty() -> None:
    clock = FakeClock()
    bucket = TokenBucket(rate=2.0, capacity=2.0, clock=clock.now, sleep=clock.sleep)
    bucket.acquire()
    bucket.acquire()
    bucket.acquire()  # 此时桶空，应该睡 0.5s 等令牌
    assert clock.sleep_log
    assert sum(clock.sleep_log) >= 0.5 - 1e-6


def test_token_bucket_burst_then_steady_rate() -> None:
    """模拟突发请求：前 capacity 个免费，之后按 rate 限速。"""
    clock = FakeClock()
    bucket = TokenBucket(rate=5.0, capacity=5.0, clock=clock.now, sleep=clock.sleep)
    # 前 5 次（容量内）应当不需要 sleep
    for _ in range(5):
        bucket.acquire()
    assert clock.sleep_log == []
    # 再来 5 次：按 5 RPS 限速，总共 >= (5/5)=1 秒
    for _ in range(5):
        bucket.acquire()
    assert sum(clock.sleep_log) >= 0.95


def test_token_bucket_invalid_rate() -> None:
    with pytest.raises(ValueError):
        TokenBucket(rate=0)


def test_token_bucket_request_more_than_capacity() -> None:
    bucket = TokenBucket(rate=5)
    with pytest.raises(ValueError):
        bucket.acquire(tokens=10)


# ---------------------------------------------------------------------------
# retry_with_backoff
# ---------------------------------------------------------------------------


def test_retry_succeeds_first_try() -> None:
    calls = {"n": 0}

    def fn() -> int:
        calls["n"] += 1
        return 42

    assert retry_with_backoff(fn, retries=3, backoff=2.0, sleep=lambda _: None) == 42
    assert calls["n"] == 1


def test_retry_succeeds_after_two_failures() -> None:
    calls = {"n": 0}

    def fn() -> int:
        calls["n"] += 1
        if calls["n"] < 3:
            raise RuntimeError("transient")
        return 7

    assert retry_with_backoff(fn, retries=3, backoff=2.0, sleep=lambda _: None) == 7
    assert calls["n"] == 3


def test_retry_exhausts_then_raises() -> None:
    calls = {"n": 0}
    backoffs: list[float] = []

    def fn() -> None:
        calls["n"] += 1
        raise RuntimeError("nope")

    with pytest.raises(FetcherError):
        retry_with_backoff(
            fn, retries=2, backoff=2.0, sleep=lambda x: backoffs.append(x), label="t"
        )
    assert calls["n"] == 3  # 原始 + 2 次重试
    # 退避 2^1, 2^2
    assert backoffs == [2.0, 4.0]


def test_retry_only_catches_specified_exceptions() -> None:
    def fn() -> None:
        raise ValueError("special")

    handler: Callable[[], None] = fn
    with pytest.raises(ValueError):
        retry_with_backoff(
            handler,
            retries=2,
            backoff=2.0,
            sleep=lambda _: None,
            on_exceptions=(RuntimeError,),
        )
