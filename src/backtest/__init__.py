"""回测引擎。"""

from src.backtest.engine import BacktestConfig, BacktestResult, load_run, run_backtest, save_run
from src.backtest.metrics import Metrics, compute_metrics
from src.backtest.report import generate_markdown, write_report

__all__ = [
    "BacktestConfig",
    "BacktestResult",
    "Metrics",
    "compute_metrics",
    "generate_markdown",
    "load_run",
    "run_backtest",
    "save_run",
    "write_report",
]
