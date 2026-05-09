"""项目自定义异常。

按模块分子类，调用方可以按需 catch。所有异常继承自 ``StockAnalysisError``，
方便顶层 CLI / 调度器统一处理。
"""

from __future__ import annotations


class StockAnalysisError(Exception):
    """项目根异常。所有自定义异常都应继承此类。"""


# ---------------------------------------------------------------------------
# 配置 / 设置
# ---------------------------------------------------------------------------


class ConfigError(StockAnalysisError):
    """配置加载、校验或缺失。"""


# ---------------------------------------------------------------------------
# 数据层
# ---------------------------------------------------------------------------


class DataError(StockAnalysisError):
    """数据层基类。"""


class FetcherError(DataError):
    """数据抓取失败（网络、限流、上游接口异常）。"""


class FetcherRateLimitError(FetcherError):
    """触发上游限流。"""


class ValidationError(DataError):
    """数据校验失败。"""


class HardValidationError(ValidationError):
    """HARD 规则不通过——必须阻断入库。"""


class StorageError(DataError):
    """落盘 / 读取 Parquet/DuckDB 失败。"""


class LoaderError(DataError):
    """统一查询层异常。"""


# ---------------------------------------------------------------------------
# 因子 / 策略 / 回测
# ---------------------------------------------------------------------------


class FactorError(StockAnalysisError):
    """因子计算异常。"""


class StrategyError(StockAnalysisError):
    """策略相关异常。"""


class BacktestError(StockAnalysisError):
    """回测异常基类。"""


class BacktestValidationError(BacktestError):
    """回测验证清单未通过。"""


class BacktestDataError(BacktestError):
    """回测所需数据缺失或不完整。"""


# ---------------------------------------------------------------------------
# 信号 / 通知
# ---------------------------------------------------------------------------


class SignalError(StockAnalysisError):
    """信号生成 / 持久化异常。"""


class NotifyError(StockAnalysisError):
    """推送渠道异常。"""


__all__ = [
    "BacktestDataError",
    "BacktestError",
    "BacktestValidationError",
    "ConfigError",
    "DataError",
    "FactorError",
    "FetcherError",
    "FetcherRateLimitError",
    "HardValidationError",
    "LoaderError",
    "NotifyError",
    "SignalError",
    "StockAnalysisError",
    "StorageError",
    "StrategyError",
    "ValidationError",
]
