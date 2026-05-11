"""断点续抓 HS300：跳过 last_update.json 已记录的 codes，只补剩余股票。

用法：
    NO_PROXY="*" uv run python scripts/resume_hs300.py
    NO_PROXY="*" uv run python scripts/resume_hs300.py --since 2020-01-01

前提：
    - data/meta/last_update.json 已存在并记录部分 kline_daily_qfq 进度
    - stock_basic + calendar 已写入（首轮 bootstrap 已完成它们）
"""

from __future__ import annotations

import argparse
import json
import os

# 禁用代理，避免 macOS 系统代理 (127.0.0.1:7897) 未启动时阻断 HTTP 调用
os.environ.setdefault("NO_PROXY", "*")
os.environ.setdefault("no_proxy", "*")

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
    pro = ts.pro_api(get_settings().tushare.token)
    end = date.today()
    for back in range(0, 90, 7):
        probe = end - timedelta(days=back)
        d = probe.strftime("%Y%m%d")
        df = pro.index_weight(index_code="000300.SH", start_date=d, end_date=d)
        if df is not None and len(df) >= 300:
            codes = sorted({c.split(".")[0] for c in df["con_code"]})
            return codes, d
    raise RuntimeError("未在最近 90 天内找到 HS300 成分股快照")


def read_done_codes() -> set[str]:
    path = get_settings().data.meta / "last_update.json"
    if not path.exists():
        return set()
    meta = json.loads(path.read_text(encoding="utf-8"))
    return set(meta.get("kline_daily_qfq", {}).keys())


def filter_stock_basic_to_hs300(hs300: set[str]) -> int:
    paths = get_settings().data
    path = paths.processed / "stock_basic.parquet"
    if not path.exists():
        return 0
    before = pd.read_parquet(path)
    after = before[before["code"].astype(str).isin(hs300)].reset_index(drop=True)
    after.to_parquet(path, index=False)
    logger.info("stock_basic 过滤: {} → {} (HS300)", len(before), len(after))
    return len(after)


def main() -> int:
    parser = argparse.ArgumentParser(description="HS300 断点续抓")
    parser.add_argument("--since", type=str, default="2020-01-01")
    args = parser.parse_args()
    since = date.fromisoformat(args.since)

    logger.info("==== HS300 resume ====")
    logger.info("Step 1/3: 拉 HS300 成分股 …")
    hs300, snapshot = get_hs300_codes()
    hs300_set = set(hs300)
    logger.info("→ {} 只 (snapshot={})", len(hs300), snapshot)

    done = read_done_codes()
    remaining = sorted(hs300_set - done)
    logger.info("已完成: {} 只 / 需续抓: {} 只", len(hs300_set & done), len(remaining))

    if not remaining:
        logger.info("✅ 全部已完成，无需续抓")
        filter_stock_basic_to_hs300(hs300_set)
        return 0

    logger.info("Step 2/3: 续抓 K 线 …")
    fetcher = TushareFetcher()
    updater = Updater(fetcher)
    t0 = time.time()
    n = updater.update_kline(remaining, since, date.today())
    elapsed = time.time() - t0
    logger.info("✅ 续抓完成 (耗时 {:.1f}s)，新增 {} 行", elapsed, n)

    logger.info("Step 3/3: stock_basic 过滤为 HS300 …")
    n_basic = filter_stock_basic_to_hs300(hs300_set)
    logger.info("stock_basic HS300 行数: {}", n_basic)

    logger.info("=" * 50)
    logger.info("✅ HS300 数据就绪")
    return 0


if __name__ == "__main__":
    sys.exit(main())
