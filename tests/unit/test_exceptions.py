"""单元测试：src.exceptions 异常层次。"""

from __future__ import annotations

from src import exceptions as exc


def test_all_inherit_from_root() -> None:
    for name in (
        "ConfigError",
        "DataError",
        "FetcherError",
        "FetcherRateLimitError",
        "ValidationError",
        "HardValidationError",
        "StorageError",
        "LoaderError",
        "FactorError",
        "StrategyError",
        "BacktestError",
        "BacktestValidationError",
        "BacktestDataError",
        "SignalError",
        "NotifyError",
    ):
        cls = getattr(exc, name)
        assert issubclass(cls, exc.StockAnalysisError), name


def test_fetcher_rate_limit_is_fetcher_error() -> None:
    assert issubclass(exc.FetcherRateLimitError, exc.FetcherError)


def test_hard_validation_is_validation_error() -> None:
    assert issubclass(exc.HardValidationError, exc.ValidationError)
