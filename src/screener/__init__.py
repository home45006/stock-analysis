"""Screener 层：信号聚合 + 排序 + 关注列表。"""

from src.screener.aggregator import AggregatedSignal, aggregate
from src.screener.ranker import rank_with_industry_diversity
from src.screener.watchlist import (
    DailyWatchlist,
    build_watchlist,
    persist_signals,
    render_markdown,
    write_markdown,
)

__all__ = [
    "AggregatedSignal",
    "DailyWatchlist",
    "aggregate",
    "build_watchlist",
    "persist_signals",
    "rank_with_industry_diversity",
    "render_markdown",
    "write_markdown",
]
