"""pytest 全局 fixtures。"""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path

import pytest

from src.settings import get_settings


@pytest.fixture(autouse=True)
def _isolate_settings_cache() -> Iterator[None]:
    """每个测试都清掉 settings 缓存，避免环境变量串扰。"""
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def tmp_config_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """提供一个隔离的空 config 目录，并通过 STOCK_CONFIG_DIR 接管。"""
    cfg = tmp_path / "config"
    cfg.mkdir()
    monkeypatch.setenv("STOCK_CONFIG_DIR", str(cfg))
    # 清掉来自宿主的 STOCK_* 环境变量，避免污染
    for key in list(os.environ):
        if key.startswith("STOCK_") and key != "STOCK_CONFIG_DIR":
            monkeypatch.delenv(key, raising=False)
    get_settings.cache_clear()
    return cfg
