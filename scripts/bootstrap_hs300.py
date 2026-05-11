"""一键清空 data/ 并从 Tushare 重抓沪深 300 成分股数据 (2020-01-01 至今)。

⚠️ 此脚本会**清空整个 data/ 目录**！谨慎使用。

用法：
    NO_PROXY="*" uv run python scripts/bootstrap_hs300.py
    NO_PROXY="*" uv run python scripts/bootstrap_hs300.py --since 2022-01-01

流程：
    1. 从 Tushare index_weight 获取最新 HS300 成分股清单（300 只）
    2. 删除 data/ 全部子目录后重建空结构
    3. 用 TushareFetcher 跑 Updater.initial_load：
        - stock_basic（全量 ~5500 只）→ 过滤为 HS300 子集
        - calendar（since ~ today）
        - kline_daily_qfq for HS300（300 只 × ~1500 交易日）
    4. 输出汇总报告
"""

from __future__ import annotations

import argparse
import os

# 禁用代理，避免 macOS 系统代理 (127.0.0.1:7897) 未启动时阻断 HTTP 调用
os.environ.setdefault("NO_PROXY", "*")
os.environ.setdefault("no_proxy", "*")

import shutil  # noqa: E402
import sys  # noqa: E402
import time  # noqa: E402
from datetime import date, timedelta  # noqa: E402

import pandas as pd  # noqa: E402
import tushare as ts  # noqa: E402
from loguru import logger  # noqa: E402

from src.data.fetchers.tushare import TushareFetcher  # noqa: E402
from src.data.updater import Updater  # noqa: E402
from src.settings import get_settings  # noqa: E402


def get_hs300_codes() -> tuple[list[str], str]:
    """获取最近一次 HS300 成分股快照。返回 (6 位代码列表, 快照日期 YYYYMMDD)。"""
    pro = ts.pro_api(get_settings().tushare.token)
    end = date.today()
    # index_weight 通常按月公布；从今天往前每 7 天探测一次，最长 90 天
    for back in range(0, 90, 7):
        probe = end - timedelta(days=back)
        d = probe.strftime("%Y%m%d")
        df = pro.index_weight(index_code="000300.SH", start_date=d, end_date=d)
        if df is not None and len(df) >= 300:
            # con_code 形如 "600519.SH"，去后缀
            codes = sorted({c.split(".")[0] for c in df["con_code"]})
            return codes, d
    raise RuntimeError("未在最近 90 天内找到 HS300 成分股快照（index_weight 返回空）")


def wipe_data_directory() -> None:
    """清空 data/ 下所有子目录后重建空结构。"""
    paths = get_settings().data
    root = paths.root_path.resolve()
    if root.exists():
        logger.warning("⚠️  正在清空：{}", root)
        for child in root.iterdir():
            if child.is_dir():
                shutil.rmtree(child)
            else:
                child.unlink()
    paths.ensure()
    logger.info("data/ 已清空并重建空子目录结构")


def filter_stock_basic_to_hs300(hs300: set[str]) -> int:
    """把 update_stock_basic 写下来的全市场表过滤为 HS300 子集。返回保留行数。"""
    paths = get_settings().data
    path = paths.processed / "stock_basic.parquet"
    if not path.exists():
        logger.warning("stock_basic.parquet 不存在，跳过过滤")
        return 0
    before = pd.read_parquet(path)
    after = before[before["code"].astype(str).isin(hs300)].reset_index(drop=True)
    after.to_parquet(path, index=False)
    logger.info("stock_basic 过滤: {} → {} (HS300)", len(before), len(after))
    return len(after)


def main() -> int:
    parser = argparse.ArgumentParser(description="一键 HS300 数据 bootstrap")
    parser.add_argument(
        "--since", type=str, default="2020-01-01",
        help="K 线起始日期 YYYY-MM-DD（默认 2020-01-01）"
    )
    parser.add_argument(
        "--skip-wipe", action="store_true",
        help="跳过清空步骤（增量模式，慎用）"
    )
    args = parser.parse_args()

    since = date.fromisoformat(args.since)
    today = date.today()

    logger.info("==== HS300 数据 bootstrap ====")
    logger.info("区间: {} ~ {}", since, today)

    # 1. 获取 HS300 成分股
    logger.info("Step 1/4: 拉取最新 HS300 成分股 ……")
    hs300_codes, snapshot = get_hs300_codes()
    logger.info("→ 获取到 {} 只成分股 (基于 {} 快照)", len(hs300_codes), snapshot)
    hs300_set = set(hs300_codes)

    # 2. 清空 data/
    if not args.skip_wipe:
        logger.info("Step 2/4: 清空 data/ ……")
        wipe_data_directory()
    else:
        logger.warning("Step 2/4: 跳过清空（--skip-wipe）")

    # 3. 初始化 fetcher + updater
    logger.info("Step 3/4: 初始化 TushareFetcher ……")
    fetcher = TushareFetcher()
    updater = Updater(fetcher)

    # 4. 全量加载
    logger.info("Step 4/4: initial_load 开始（预计 5-10 分钟）……")
    t0 = time.time()
    results = updater.initial_load(since=since, codes=hs300_codes)
    elapsed = time.time() - t0

    # 5. 把 stock_basic 过滤为 HS300 子集
    n_basic_filtered = filter_stock_basic_to_hs300(hs300_set)

    # 汇总
    logger.info("=" * 50)
    logger.info("✅ Bootstrap 完成 (耗时 {:.1f}s)", elapsed)
    logger.info("  stock_basic（过滤前）: {} 行", results.get("stock_basic", 0))
    logger.info("  stock_basic（HS300 过滤后）: {} 行", n_basic_filtered)
    logger.info("  calendar              : {} 行", results.get("calendar", 0))
    logger.info("  kline_daily_qfq       : {} 行", results.get("kline", 0))
    logger.info("=" * 50)
    return 0


if __name__ == "__main__":
    sys.exit(main())
