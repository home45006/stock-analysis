"""单元测试：src.settings 配置加载与覆盖优先级。"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from src.exceptions import ConfigError
from src.settings import Settings, get_settings


def _write_yaml(path: Path, data: dict[str, object]) -> None:
    path.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")


def test_defaults_applied_when_no_yaml(tmp_config_dir: Path) -> None:
    s = Settings()
    assert s.fetcher.rate_limit_per_sec == 5.0
    assert s.fetcher.retry_max == 3
    assert s.locale.timezone == "Asia/Shanghai"
    assert s.backtest.benchmark == "000300.SH"


def test_yaml_overrides_defaults(tmp_config_dir: Path) -> None:
    _write_yaml(
        tmp_config_dir / "settings.yaml",
        {
            "fetcher": {"rate_limit_per_sec": 2.5, "retry_max": 1},
            "locale": {"timezone": "UTC"},
        },
    )
    s = Settings()
    assert s.fetcher.rate_limit_per_sec == 2.5
    assert s.fetcher.retry_max == 1
    assert s.locale.timezone == "UTC"
    # 未覆盖项保持默认
    assert s.fetcher.timeout == 30


def test_secrets_yaml_merges_over_settings_yaml(tmp_config_dir: Path) -> None:
    _write_yaml(
        tmp_config_dir / "settings.yaml",
        {"notify": {"enabled": False, "channels": ["email"]}},
    )
    _write_yaml(
        tmp_config_dir / "secrets.yaml",
        {"notify": {"enabled": True}},
    )
    s = Settings()
    assert s.notify.enabled is True
    assert s.notify.channels == ["email"]


def test_env_var_overrides_yaml(tmp_config_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _write_yaml(
        tmp_config_dir / "settings.yaml",
        {"fetcher": {"rate_limit_per_sec": 2.0}},
    )
    monkeypatch.setenv("STOCK_FETCHER__RATE_LIMIT_PER_SEC", "9")
    s = Settings()
    assert s.fetcher.rate_limit_per_sec == 9.0


def test_invalid_yaml_raises_config_error(tmp_config_dir: Path) -> None:
    (tmp_config_dir / "settings.yaml").write_text("not: valid: yaml: :", encoding="utf-8")
    with pytest.raises(ConfigError):
        Settings()


def test_yaml_top_level_must_be_mapping(tmp_config_dir: Path) -> None:
    (tmp_config_dir / "settings.yaml").write_text("- 1\n- 2\n", encoding="utf-8")
    with pytest.raises(ConfigError):
        Settings()


def test_paths_resolution(tmp_config_dir: Path) -> None:
    _write_yaml(tmp_config_dir / "settings.yaml", {"data": {"root_path": "/tmp/some-root"}})
    s = Settings()
    assert s.data.root_path == Path("/tmp/some-root")
    assert s.data.processed == Path("/tmp/some-root/processed")
    assert s.data.factors == Path("/tmp/some-root/factors")


def test_paths_ensure_creates_directories(tmp_config_dir: Path, tmp_path: Path) -> None:
    _write_yaml(tmp_config_dir / "settings.yaml", {"data": {"root_path": str(tmp_path / "d")}})
    s = Settings()
    s.data.ensure()
    for sub in ("raw", "processed", "factors", "signals", "backtest", "meta"):
        assert (tmp_path / "d" / sub).is_dir()


def test_get_settings_is_cached(tmp_config_dir: Path) -> None:
    a = get_settings()
    b = get_settings()
    assert a is b


def test_validation_rejects_negative_rate_limit(tmp_config_dir: Path) -> None:
    _write_yaml(
        tmp_config_dir / "settings.yaml",
        {"fetcher": {"rate_limit_per_sec": -1}},
    )
    with pytest.raises(ValidationError):
        Settings()
