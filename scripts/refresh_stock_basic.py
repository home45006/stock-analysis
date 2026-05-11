"""仅重抓 stock_basic（补齐 list_date / industry），不影响 kline。"""

from __future__ import annotations

import json
import os

os.environ.setdefault("NO_PROXY", "*")
os.environ.setdefault("no_proxy", "*")

import sys  # noqa: E402

import pandas as pd  # noqa: E402
from loguru import logger  # noqa: E402

from src.data.fetchers.tushare import TushareFetcher  # noqa: E402
from src.data.updater import Updater  # noqa: E402
from src.settings import get_settings  # noqa: E402


def main() -> int:
    # 读 HS300 列表（从 last_update 里取已完成 codes 即可）
    meta_path = get_settings().data.meta / "last_update.json"
    meta = json.loads(meta_path.read_text())
    hs300 = set(meta.get("kline_daily_qfq", {}).keys())
    logger.info("HS300 codes from last_update: {}", len(hs300))

    fetcher = TushareFetcher()
    updater = Updater(fetcher)
    logger.info("拉 stock_basic（含 list_date）…")
    n = updater.update_stock_basic()
    logger.info("全市场 stock_basic 写入 {} 行", n)

    # 过滤到 HS300
    path = get_settings().data.processed / "stock_basic.parquet"
    df = pd.read_parquet(path)
    after = df[df["code"].astype(str).isin(hs300)].reset_index(drop=True)
    after.to_parquet(path, index=False)
    logger.info("过滤后 HS300 行数: {}", len(after))
    logger.info("list_date 非空率: {}/{}", after["list_date"].notna().sum(), len(after))
    return 0


if __name__ == "__main__":
    sys.exit(main())
