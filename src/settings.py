"""全局配置加载。

加载优先级：环境变量 > config/secrets.yaml > config/settings.yaml > 代码默认值。

环境变量命名：``STOCK_<嵌套路径大写>``，分隔符 ``__``，
例如 ``STOCK_DATA__ROOT_PATH=/srv/stock/data``。

使用方式：

    >>> from src.settings import settings, paths
    >>> settings.fetcher.rate_limit_per_sec
    5
    >>> paths.processed
    PosixPath('data/processed')
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, Field, field_validator
from pydantic_settings import BaseSettings, PydanticBaseSettingsSource, SettingsConfigDict

from src.exceptions import ConfigError

# ---------------------------------------------------------------------------
# 子配置
# ---------------------------------------------------------------------------


class DataPathsConfig(BaseModel):
    root_path: Path = Path("./data")
    raw_subpath: str = "raw"
    processed_subpath: str = "processed"
    cache_subpath: str = "cache"
    audit_subpath: str = "audit"
    quarantine_subpath: str = "quarantine"
    factors_subpath: str = "factors"
    signals_subpath: str = "signals"
    backtest_subpath: str = "backtest"
    meta_subpath: str = "meta"

    @property
    def raw(self) -> Path:
        return self.root_path / self.raw_subpath

    @property
    def processed(self) -> Path:
        return self.root_path / self.processed_subpath

    @property
    def cache(self) -> Path:
        return self.root_path / self.cache_subpath

    @property
    def audit(self) -> Path:
        return self.root_path / self.audit_subpath

    @property
    def quarantine(self) -> Path:
        return self.root_path / self.quarantine_subpath

    @property
    def factors(self) -> Path:
        return self.root_path / self.factors_subpath

    @property
    def signals(self) -> Path:
        return self.root_path / self.signals_subpath

    @property
    def backtest(self) -> Path:
        return self.root_path / self.backtest_subpath

    @property
    def meta(self) -> Path:
        return self.root_path / self.meta_subpath

    def ensure(self) -> None:
        """创建全部子目录（idempotent）。"""
        for attr in (
            "raw",
            "processed",
            "cache",
            "audit",
            "quarantine",
            "factors",
            "signals",
            "backtest",
            "meta",
        ):
            getattr(self, attr).mkdir(parents=True, exist_ok=True)


class DuckDBConfig(BaseModel):
    database_path: str = ":memory:"
    threads: int = Field(default=4, ge=1)
    memory_limit: str = "4GB"


class FetcherConfig(BaseModel):
    rate_limit_per_sec: float = Field(default=5.0, gt=0)
    retry_max: int = Field(default=3, ge=0)
    retry_backoff: float = Field(default=2.0, ge=1.0)
    timeout: int = Field(default=30, ge=1)
    batch_size: int = Field(default=100, ge=1)
    # 数据源策略：akshare（默认，单源）/ tushare（仅主源）/ fallback（双源容灾）
    source_strategy: Literal["akshare", "tushare", "fallback"] = "akshare"
    # Tushare 限频（每分钟），按会员等级配置；TushareFetcher 内部按 / 60 转 QPS
    tushare_rate_limit_per_min: int = Field(default=500, ge=1)
    # FallbackFetcher 累计降级告警阈值（1 小时内 ≥ 此值触发 WARNING）
    fallback_alert_threshold_per_hour: int = Field(default=5, ge=1)


class TushareConfig(BaseModel):
    """Tushare 凭证。

    放顶层（而非嵌在 FetcherConfig 内）的原因：
    - 与既有 config/secrets.example.yaml 的 tushare.token 约定保持一致
    - 未来非 fetcher 用途（独立财务客户端、指数组件等）可复用同一凭证
    """

    token: str | None = None


class LocaleConfig(BaseModel):
    timezone: str = "Asia/Shanghai"
    market: str = "A_SHARE"


class LoggingConfig(BaseModel):
    level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    rotation: str = "1 day"
    retention: str = "30 days"
    format: Literal["json", "text"] = "text"


class SchedulerConfig(BaseModel):
    daily_update_time: str = "17:00"
    signal_generation_time: str = "17:30"


class NotifyConfig(BaseModel):
    enabled: bool = False
    channels: list[Literal["email", "dingtalk"]] = Field(
        default_factory=lambda: ["email"]  # type: ignore[arg-type]
    )
    on_signal: bool = True
    on_error: bool = True


class RiskConfig(BaseModel):
    capital_total: float = Field(default=1_000_000, gt=0)
    max_positions: int = Field(default=10, ge=1)
    max_single_weight: float = Field(default=0.10, gt=0, le=1)
    max_industry_weight: float = Field(default=0.30, gt=0, le=1)
    max_drawdown_stop: float = Field(default=0.20, gt=0, le=1)
    liquidity_min_amount: float = Field(default=5e7, ge=0)


class BacktestConfig(BaseModel):
    fee_rate: float = Field(default=0.00025, ge=0, le=0.01)
    fee_min: float = Field(default=5.0, ge=0)
    stamp_duty: float = Field(default=0.0005, ge=0, le=0.01)
    slippage: float = Field(default=0.001, ge=0, le=0.05)
    benchmark: str = "000300.SH"
    enforce_t_plus_1: bool = True
    enforce_price_limit: bool = True
    enforce_suspension: bool = True
    exclude_st: bool = True
    exclude_new_listing_days: int = Field(default=60, ge=0)


# ---------------------------------------------------------------------------
# 顶层
# ---------------------------------------------------------------------------


def _yaml_source(path: Path) -> dict[str, Any]:
    """安全加载 yaml；不存在返回空字典；非 dict 抛 ConfigError。"""
    if not path.exists():
        return {}
    try:
        with path.open("r", encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
    except yaml.YAMLError as e:
        raise ConfigError(f"failed to parse {path}: {e}") from e
    if not isinstance(data, dict):
        raise ConfigError(f"{path} 顶层必须是 mapping，得到 {type(data).__name__}")
    return data


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    """递归合并 override 进 base，override 优先。"""
    out = dict(base)
    for k, v in override.items():
        if k in out and isinstance(out[k], dict) and isinstance(v, dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = v
    return out


class _YamlConfigSource(PydanticBaseSettingsSource):
    """pydantic-settings 自定义 source：从 settings.yaml + secrets.yaml 加载。"""

    def __init__(self, settings_cls: type[BaseSettings], config_dir: Path) -> None:
        super().__init__(settings_cls)
        self._config_dir = config_dir

    def _load(self) -> dict[str, Any]:
        merged = _yaml_source(self._config_dir / "settings.yaml")
        secrets = _yaml_source(self._config_dir / "secrets.yaml")
        return _deep_merge(merged, secrets)

    def get_field_value(self, field: Any, field_name: str) -> tuple[Any, str, bool]:  # noqa: ARG002
        return None, field_name, False

    def __call__(self) -> dict[str, Any]:
        return self._load()


def _config_dir() -> Path:
    """允许通过 STOCK_CONFIG_DIR 覆盖配置目录（便于测试）。"""
    import os

    raw = os.environ.get("STOCK_CONFIG_DIR")
    return Path(raw) if raw else Path("config")


class Settings(BaseSettings):
    """全局设置。"""

    model_config = SettingsConfigDict(
        env_prefix="STOCK_",
        env_nested_delimiter="__",
        case_sensitive=False,
        extra="ignore",
    )

    data: DataPathsConfig = Field(default_factory=DataPathsConfig)
    duckdb: DuckDBConfig = Field(default_factory=DuckDBConfig)
    fetcher: FetcherConfig = Field(default_factory=FetcherConfig)
    tushare: TushareConfig = Field(default_factory=TushareConfig)
    locale: LocaleConfig = Field(default_factory=LocaleConfig)
    logging: LoggingConfig = Field(default_factory=LoggingConfig)
    scheduler: SchedulerConfig = Field(default_factory=SchedulerConfig)
    notify: NotifyConfig = Field(default_factory=NotifyConfig)
    risk: RiskConfig = Field(default_factory=RiskConfig)
    backtest: BacktestConfig = Field(default_factory=BacktestConfig)

    @field_validator("data", mode="before")
    @classmethod
    def _coerce_data(cls, v: Any) -> Any:
        if isinstance(v, dict) and "root_path" in v and isinstance(v["root_path"], str):
            v = {**v, "root_path": Path(v["root_path"])}
        return v

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        # 优先级（从高到低）：env > yaml > init defaults
        yaml_source = _YamlConfigSource(settings_cls, _config_dir())
        return (env_settings, dotenv_settings, yaml_source, init_settings, file_secret_settings)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """缓存全局 Settings 单例。测试中可调用 ``get_settings.cache_clear()``。"""
    return Settings()


# 模块级方便访问
settings: Settings = get_settings()
paths: DataPathsConfig = settings.data


__all__ = [
    "BacktestConfig",
    "DataPathsConfig",
    "DuckDBConfig",
    "FetcherConfig",
    "LocaleConfig",
    "LoggingConfig",
    "NotifyConfig",
    "RiskConfig",
    "SchedulerConfig",
    "Settings",
    "TushareConfig",
    "get_settings",
    "paths",
    "settings",
]
