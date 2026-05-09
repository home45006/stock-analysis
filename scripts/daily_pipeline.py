"""每日全流程：更新数据 → 重算因子 → 生成信号 → 推送。

设计为可被 cron / systemd timer / APScheduler 直接调用。本脚本不做调度本身。

调用：

    uv run python scripts/daily_pipeline.py [--date YYYY-MM-DD]
"""

from __future__ import annotations

import argparse
import sys
from datetime import date, datetime, timedelta
from typing import Any

import pandas as pd
from loguru import logger

from src.data.fetcher import default_fetcher
from src.data.loader import Loader
from src.data.schemas import factors_daily_schema
from src.data.storage import write_partitioned
from src.data.updater import Updater
from src.factors import DEFAULT_FACTORS, compute_factors
from src.screener.watchlist import build_watchlist, persist_signals
from src.settings import get_settings
from src.strategies import get_strategy


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="daily stock-analysis pipeline")
    parser.add_argument(
        "--date",
        default=None,
        help="截面日期 YYYY-MM-DD；默认当日",
    )
    parser.add_argument(
        "--strategies",
        default="trend_ma,macd_momentum,oversold_rebound,industry_rotation",
        help="逗号分隔的策略名",
    )
    parser.add_argument("--top", type=int, default=20)
    parser.add_argument(
        "--skip-update", action="store_true", help="跳过数据更新（开发调试用）"
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    target = (
        datetime.strptime(args.date, "%Y-%m-%d").date() if args.date else date.today()
    )
    logger.info("=== daily pipeline start: as_of={} ===", target)

    # 1. 数据更新
    if not args.skip_update:
        logger.info("step 1/4: data update")
        updater = Updater(default_fetcher())
        updater.daily_increment()

    # 2. 因子重算
    logger.info("step 2/4: factor recompute")
    loader = Loader()
    universe = loader.get_universe(target)
    panel = loader.get_kline(universe, target - timedelta(days=300), target)
    factors = compute_factors(panel, as_of=target) if not panel.empty else pd.DataFrame()
    if not factors.empty:
        schema = factors_daily_schema([f.name for f in DEFAULT_FACTORS])
        write_partitioned(factors, schema, get_settings().data.processed / "factors_daily")
        logger.info("factors written: {} rows", len(factors))

    # 3. 信号生成
    logger.info("step 3/4: signal generation")
    strategy_names = [n.strip() for n in args.strategies.split(",")]
    instances: dict[str, Any] = {n: get_strategy(n)(loader=loader) for n in strategy_names}
    sets = [s.generate_signals(target) for s in instances.values()]
    basic_path = get_settings().data.processed / "stock_basic.parquet"
    basic = pd.read_parquet(basic_path) if basic_path.exists() else pd.DataFrame()

    watchlist = build_watchlist(
        signal_sets=sets,
        as_of=target,
        basic=basic,
        explainers=instances,
        top_n=args.top,
    )
    persist_signals(watchlist)
    logger.info("watchlist: {} stocks selected", len(watchlist.items))

    # 4. 推送
    logger.info("step 4/4: notify")
    settings = get_settings()
    if not settings.notify.enabled or not watchlist.items:
        logger.info("notify disabled or empty watchlist")
        return 0

    payload_lines = [f"{i + 1}. {item.code} (score={item.score:.1f})" for i, item in enumerate(watchlist.items)]
    body = f"[{target}] 今日关注 Top {len(watchlist.items)}\n" + "\n".join(payload_lines)
    logger.info("notify body:\n{}", body)
    # 实际渠道接入交由 secrets 配置驱动；此处只 log 摘要
    return 0


if __name__ == "__main__":
    sys.exit(main())
