"""Smoke tests - 项目骨架是否能跑起来。"""

from __future__ import annotations

import src
from src import __version__


def test_package_importable() -> None:
    assert src is not None


def test_version_is_set() -> None:
    assert isinstance(__version__, str)
    assert __version__.count(".") >= 2
