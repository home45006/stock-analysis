"""单元测试：default_fetcher() 按 source_strategy 路由到正确的具体实现。

不实际调用任何外部 API：mock 各 Fetcher 子类的 __init__ 和上游依赖。
"""

from __future__ import annotations

import sys
import types
from unittest.mock import MagicMock

import pytest

from src.exceptions import ConfigError, FetcherError


def _patch_settings(monkeypatch: pytest.MonkeyPatch, **fetcher_overrides: object) -> None:
    """把 get_settings() 替换成返回可控对象。

    fetcher 字段必须是真的 FetcherConfig（基类构造时要读 rate_limit_per_sec），
    其它字段用 MagicMock 即可。绕过 pydantic 校验是为了能验证工厂对未知策略的防御。
    """
    from src.data import fetcher as fetcher_mod
    from src.settings import FetcherConfig

    cfg = FetcherConfig()
    object.__setattr__(
        cfg, "source_strategy", fetcher_overrides.get("source_strategy", "akshare")
    )
    fake = MagicMock()
    fake.fetcher = cfg
    monkeypatch.setattr(fetcher_mod, "get_settings", lambda: fake)


def _stub_external_libs(monkeypatch: pytest.MonkeyPatch) -> None:
    """假装 akshare / tushare 已安装，避免实际 import 真模块。"""
    fake_ak = types.ModuleType("akshare")
    fake_ts = types.ModuleType("tushare")
    fake_ts.set_token = MagicMock()  # type: ignore[attr-defined]
    fake_ts.pro_api = MagicMock(return_value=MagicMock())  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "akshare", fake_ak)
    monkeypatch.setitem(sys.modules, "tushare", fake_ts)


def test_factory_returns_akshare_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    _stub_external_libs(monkeypatch)
    _patch_settings(monkeypatch, source_strategy="akshare")
    from src.data.fetcher import AKShareFetcher, default_fetcher

    f = default_fetcher()
    assert isinstance(f, AKShareFetcher)


def test_factory_returns_tushare(monkeypatch: pytest.MonkeyPatch) -> None:
    _stub_external_libs(monkeypatch)
    _patch_settings(monkeypatch, source_strategy="tushare")
    from src.data import fetcher as fetcher_mod
    from src.data.fetchers import tushare as ts_mod

    fake_tushare_settings = MagicMock()
    fake_tushare_settings.tushare.token = "tok"
    monkeypatch.setattr(ts_mod, "get_settings", lambda: fake_tushare_settings)

    f = fetcher_mod.default_fetcher()
    assert isinstance(f, fetcher_mod.TushareFetcher)


def test_factory_returns_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    _stub_external_libs(monkeypatch)
    _patch_settings(monkeypatch, source_strategy="fallback")
    from src.data import fetcher as fetcher_mod
    from src.data.fetchers import tushare as ts_mod

    fake_tushare_settings = MagicMock()
    fake_tushare_settings.tushare.token = "tok"
    monkeypatch.setattr(ts_mod, "get_settings", lambda: fake_tushare_settings)

    f = fetcher_mod.default_fetcher()
    assert isinstance(f, fetcher_mod.FallbackFetcher)
    assert isinstance(f._primary, fetcher_mod.TushareFetcher)
    assert isinstance(f._backup, fetcher_mod.AKShareFetcher)


def test_factory_rejects_unknown_strategy(monkeypatch: pytest.MonkeyPatch) -> None:
    _stub_external_libs(monkeypatch)
    _patch_settings(monkeypatch, source_strategy="bogus")
    from src.data.fetcher import default_fetcher

    with pytest.raises(ConfigError, match="bogus"):
        default_fetcher()


def test_factory_tushare_propagates_missing_token(monkeypatch: pytest.MonkeyPatch) -> None:
    _stub_external_libs(monkeypatch)
    _patch_settings(monkeypatch, source_strategy="tushare")
    from src.data import fetcher as fetcher_mod
    from src.data.fetchers import tushare as ts_mod

    fake_tushare_settings = MagicMock()
    fake_tushare_settings.tushare.token = None
    monkeypatch.setattr(ts_mod, "get_settings", lambda: fake_tushare_settings)

    with pytest.raises(FetcherError, match="token 缺失"):
        fetcher_mod.default_fetcher()
