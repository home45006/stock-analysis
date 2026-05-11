"""单元测试：FallbackFetcher 容灾切换、计数、审计。

不打网络：用同步的 fake Fetcher，控制其方法返回值/抛异常验证降级行为。
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from src.data.fetcher import Fetcher
from src.data.fetchers.fallback import FallbackFetcher
from src.exceptions import FetcherError, FetcherRateLimitError
from src.settings import FetcherConfig

# ---------------------------------------------------------------------------
# 测试桩
# ---------------------------------------------------------------------------


class _FakeFetcher(Fetcher):
    """方法返回值/异常完全可控的假 Fetcher。"""

    def __init__(self, name: str, config: FetcherConfig | None = None) -> None:
        super().__init__(config=config or FetcherConfig())
        self.name = name
        self.behaviors: dict[str, object] = {}
        self.calls: list[tuple[str, tuple, dict]] = []

    def _resolve(self, method: str, *args: object, **kwargs: object) -> pd.DataFrame:
        self.calls.append((method, args, kwargs))
        out = self.behaviors.get(method)
        if isinstance(out, Exception):
            raise out
        if callable(out):
            return out(*args, **kwargs)
        if isinstance(out, pd.DataFrame):
            return out
        # 默认空 DataFrame
        return pd.DataFrame({"src": [self.name]})

    def fetch_kline_daily(self, code, start, end, *, adjust="qfq"):
        return self._resolve("fetch_kline_daily", code, start, end, adjust=adjust)

    def fetch_stock_basic(self):
        return self._resolve("fetch_stock_basic")

    def fetch_calendar(self, start, end):
        return self._resolve("fetch_calendar", start, end)

    def fetch_financial_report(self, code):
        return self._resolve("fetch_financial_report", code)

    def fetch_north_money(self, start, end):
        return self._resolve("fetch_north_money", start, end)

    def fetch_dragon_tiger(self, start, end):
        return self._resolve("fetch_dragon_tiger", start, end)


@pytest.fixture
def isolated_audit(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """把审计目录指向 tmp_path，并清掉 settings cache。"""
    from src import settings as settings_mod

    settings_mod.get_settings.cache_clear()
    monkeypatch.setenv("STOCK_DATA__ROOT_PATH", str(tmp_path))
    settings_mod.get_settings.cache_clear()
    yield tmp_path / "audit"
    settings_mod.get_settings.cache_clear()


def _make_fallback() -> tuple[FallbackFetcher, _FakeFetcher, _FakeFetcher]:
    primary = _FakeFetcher("primary")
    backup = _FakeFetcher("backup")
    return FallbackFetcher(primary, backup), primary, backup


# ---------------------------------------------------------------------------
# 路径 1：主源成功，不调备源
# ---------------------------------------------------------------------------


def test_primary_success_does_not_call_backup(isolated_audit: Path) -> None:
    ff, primary, backup = _make_fallback()
    primary.behaviors["fetch_stock_basic"] = pd.DataFrame({"code": ["600000"]})

    df = ff.fetch_stock_basic()

    assert df["code"].tolist() == ["600000"]
    assert len(primary.calls) == 1
    assert len(backup.calls) == 0
    assert ff.stats.snapshot()["primary_success"]["fetch_stock_basic"] == 1


# ---------------------------------------------------------------------------
# 路径 2：主源 FetcherError → 切备源
# ---------------------------------------------------------------------------


def test_primary_error_triggers_fallback(isolated_audit: Path) -> None:
    ff, primary, backup = _make_fallback()
    primary.behaviors["fetch_stock_basic"] = FetcherError("主源挂了")
    backup.behaviors["fetch_stock_basic"] = pd.DataFrame({"code": ["600000"]})

    df = ff.fetch_stock_basic()

    assert df["code"].tolist() == ["600000"]
    assert len(primary.calls) == 1
    assert len(backup.calls) == 1
    snap = ff.stats.snapshot()
    assert snap["fallback_count"]["fetch_stock_basic"] == 1
    assert snap["backup_success"]["fetch_stock_basic"] == 1


def test_primary_rate_limit_triggers_fallback(isolated_audit: Path) -> None:
    ff, primary, backup = _make_fallback()
    primary.behaviors["fetch_kline_daily"] = FetcherRateLimitError("被限频")
    backup.behaviors["fetch_kline_daily"] = pd.DataFrame({"date": [date(2026, 1, 5)]})

    df = ff.fetch_kline_daily("600000", date(2026, 1, 1), date(2026, 1, 31))

    assert len(df) == 1
    assert ff.stats.snapshot()["fallback_count"]["fetch_kline_daily"] == 1


# ---------------------------------------------------------------------------
# 路径 3：主备都失败
# ---------------------------------------------------------------------------


def test_both_failed_raises_with_chain(isolated_audit: Path) -> None:
    ff, primary, backup = _make_fallback()
    primary.behaviors["fetch_stock_basic"] = FetcherError("primary down")
    backup.behaviors["fetch_stock_basic"] = RuntimeError("backup down")

    with pytest.raises(FetcherError, match="primary 与 backup 同时失败") as exc_info:
        ff.fetch_stock_basic()

    assert "primary down" in str(exc_info.value)
    assert "backup down" in str(exc_info.value)
    assert ff.stats.snapshot()["total_failure"]["fetch_stock_basic"] == 1


# ---------------------------------------------------------------------------
# 路径 4：每方法独立判定
# ---------------------------------------------------------------------------


def test_per_method_independence(isolated_audit: Path) -> None:
    """主源 kline 失败不影响 stock_basic：两个方法各自走自己的源。"""
    ff, primary, backup = _make_fallback()
    primary.behaviors["fetch_kline_daily"] = FetcherError("kline 接口下线")
    primary.behaviors["fetch_stock_basic"] = pd.DataFrame({"code": ["600519"]})
    backup.behaviors["fetch_kline_daily"] = pd.DataFrame({"close": [100.0]})

    kline = ff.fetch_kline_daily("600519", date(2026, 1, 1), date(2026, 1, 5))
    basic = ff.fetch_stock_basic()

    assert kline["close"].tolist() == [100.0]
    assert basic["code"].tolist() == ["600519"]
    snap = ff.stats.snapshot()
    assert snap["fallback_count"]["fetch_kline_daily"] == 1
    assert snap["primary_success"]["fetch_stock_basic"] == 1
    assert "fetch_stock_basic" not in snap["fallback_count"]


# ---------------------------------------------------------------------------
# 审计文件
# ---------------------------------------------------------------------------


def test_fallback_writes_audit_event(isolated_audit: Path) -> None:
    ff, primary, backup = _make_fallback()
    primary.behaviors["fetch_stock_basic"] = FetcherError("ts down")
    backup.behaviors["fetch_stock_basic"] = pd.DataFrame({"code": ["600000"]})

    ff.fetch_stock_basic()

    audit_file = isolated_audit / "fallback_events.jsonl"
    assert audit_file.exists()
    lines = audit_file.read_text(encoding="utf-8").strip().split("\n")
    assert len(lines) == 1
    rec = json.loads(lines[0])
    assert rec["method"] == "fetch_stock_basic"
    assert rec["status"] == "fallback_ok"
    assert "ts down" in rec["primary_error"]


def test_both_failed_writes_audit(isolated_audit: Path) -> None:
    ff, primary, backup = _make_fallback()
    primary.behaviors["fetch_stock_basic"] = FetcherError("p")
    backup.behaviors["fetch_stock_basic"] = RuntimeError("b")

    with pytest.raises(FetcherError):
        ff.fetch_stock_basic()

    audit_file = isolated_audit / "fallback_events.jsonl"
    rec = json.loads(audit_file.read_text(encoding="utf-8").strip())
    assert rec["status"] == "both_failed"
    assert "p" in rec["primary_error"]
    assert "b" in rec["backup_error"]


# ---------------------------------------------------------------------------
# 参数透传
# ---------------------------------------------------------------------------


def test_kwargs_passed_through_to_both_sources(isolated_audit: Path) -> None:
    ff, primary, backup = _make_fallback()
    primary.behaviors["fetch_kline_daily"] = FetcherError("p")

    ff.fetch_kline_daily("600519", date(2026, 1, 1), date(2026, 1, 31), adjust="hfq")

    assert primary.calls[0][2] == {"adjust": "hfq"}
    assert backup.calls[0][2] == {"adjust": "hfq"}


# ---------------------------------------------------------------------------
# 构造校验
# ---------------------------------------------------------------------------


def test_rejects_same_instance_for_both() -> None:
    f = _FakeFetcher("only")
    with pytest.raises(ValueError, match="不能是同一个"):
        FallbackFetcher(f, f)
