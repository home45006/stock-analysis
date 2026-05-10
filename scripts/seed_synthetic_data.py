"""一键填充合成数据到 data/processed/，让全流水线在真实 parquet 上工作。

调用：

    uv run python scripts/seed_synthetic_data.py \
        --n-stocks 30 --years 5 --out data/

特点：
- 数据严格通过 K1-K10 校验（OHLC 关系、turnover<100%、|pct|<11%）
- 30 只股票分布在 6 个行业，避免行业过滤抖动
- 上市日早于回测起点足够远，规避 new_listing 过滤
- 多种行情风格（趋势/震荡/反弹），让不同策略都能产出信号
"""

from __future__ import annotations

import argparse
import sys
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.data.schemas import (  # noqa: E402
    KLINE_DAILY_QFQ,
    STOCK_BASIC,
    TRADING_CALENDAR,
    cast_to_schema,
)
from src.data.storage import atomic_write_parquet, write_full, write_partitioned  # noqa: E402

# 6 个行业 × 5 只股票 = 30 只
_INDUSTRY_POOL = {
    "食品饮料": "SH",
    "电子": "SZ",
    "新能源": "SZ",
    "医药生物": "SH",
    "金融": "SH",
    "汽车": "SH",
}

# 行情风格：每个 industry 给一种偏置，让 4 个策略都能命中
_REGIME = {
    "食品饮料": dict(drift=0.0006, vol=0.012),  # 慢牛
    "电子": dict(drift=0.0015, vol=0.025),  # 强趋势
    "新能源": dict(drift=0.0010, vol=0.028),  # 高波动趋势
    "医药生物": dict(drift=0.0002, vol=0.018),  # 震荡
    "金融": dict(drift=0.0003, vol=0.014),  # 慢牛低波
    "汽车": dict(drift=0.0008, vol=0.020),  # 中等趋势
}


def _generate_codes(n: int) -> list[tuple[str, str, str]]:
    """返回 [(code, industry, exchange), ...]。"""
    out = []
    rng = np.random.default_rng(42)
    industries = list(_INDUSTRY_POOL.keys())
    per_ind = max(1, n // len(industries))
    for ind in industries:
        for _ in range(per_ind):
            ex = _INDUSTRY_POOL[ind]
            if ex == "SH":
                code = f"6{rng.integers(0, 99999):05d}"
            else:
                prefix = rng.choice(["00", "30"])
                code = f"{prefix}{rng.integers(0, 9999):04d}"
            out.append((code, ind, ex))
    # de-dup by code
    seen = set()
    uniq = []
    for c, i, e in out:
        if c in seen:
            continue
        seen.add(c)
        uniq.append((c, i, e))
    return uniq[:n]


def _trading_days(start: date, end: date) -> list[date]:
    days = []
    d = start
    while d <= end:
        if d.weekday() < 5:
            days.append(d)
        d += timedelta(days=1)
    return days


def _generate_kline(code: str, industry: str, days: list[date], seed: int) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    regime = _REGIME[industry]
    n = len(days)

    # 收益率：基础 drift + 自相关项 + 行业噪声
    base_ret = rng.normal(regime["drift"], regime["vol"], n)
    # 加一点动量自相关，让趋势策略有效
    rho = 0.10
    ret = base_ret.copy()
    for i in range(1, n):
        ret[i] = base_ret[i] + rho * ret[i - 1]
    # 偶尔注入一次大跌，制造超卖反弹机会
    drops = rng.choice(n, size=max(1, n // 250), replace=False)
    ret[drops] = -0.06 + rng.normal(0, 0.005, len(drops))

    # 把单日 |涨跌幅| 限制在 11% 以内（K9 SOFT 但仍想避免）
    ret = np.clip(ret, -0.099, 0.099)

    # 价格序列
    init_price = 10.0 + rng.uniform(0, 50)
    close = init_price * np.exp(np.cumsum(ret))

    # OHLC：用 close 派生，保证 high >= max(open, close), low <= min(open, close)
    open_ = close * (1 + rng.normal(0, 0.003, n))
    open_[0] = close[0]
    daily_vol = np.abs(rng.normal(0, 0.008, n))
    high = np.maximum(close, open_) * (1 + daily_vol)
    low = np.minimum(close, open_) * (1 - daily_vol)
    # 严格保证 high>=max(open,close) 和 low<=min(open,close)
    high = np.maximum(high, np.maximum(close, open_))
    low = np.minimum(low, np.minimum(close, open_))
    # 都 > 0
    low = np.maximum(low, 0.01)

    # 量与额：让趋势日量更大（量比 > 1.5 时趋势策略才会触发）
    base_volume = rng.lognormal(mean=14, sigma=0.5, size=n)  # ~ 1e6 ~ 1e7
    volume_mult = 1.0 + 1.5 * np.clip(ret * 50, -1, 1)  # 趋势日 *2-3
    volume = (base_volume * volume_mult).astype("int64")
    volume = np.maximum(volume, 100)
    amount = volume * close
    # turnover = volume / float_share；假设 float_share = 1e9
    turnover = np.clip(volume / 1e9, 0, 0.30)

    pct_change = np.concatenate([[0.0], np.diff(close) / close[:-1]])
    pct_change = np.clip(pct_change, -0.11, 0.11)

    return pd.DataFrame(
        {
            "date": days,
            "code": code,
            "open": open_,
            "high": high,
            "low": low,
            "close": close,
            "volume": volume,
            "amount": amount,
            "turnover": turnover,
            "pct_change": pct_change,
            "is_trading": np.ones(n, dtype="int8"),
        }
    )


def _generate_basic(stocks: list[tuple[str, str, str]], list_date: date) -> pd.DataFrame:
    rng = np.random.default_rng(7)
    rows = []
    for code, industry, exchange in stocks:
        rows.append(
            {
                "code": code,
                "name": f"DEMO_{code}",  # 不含 ST
                "exchange": exchange,
                "board": "main",
                "industry_l1": industry,
                "industry_l2": None,
                "industry_l3": None,
                "list_date": list_date - timedelta(days=int(rng.integers(365, 365 * 5))),
                "delist_date": None,
                "status": "normal",
                "total_share": int(rng.integers(5, 50)) * 10**8,
                "float_share": int(rng.integers(3, 30)) * 10**8,
            }
        )
    df = pd.DataFrame(rows)
    df["total_share"] = df[["total_share", "float_share"]].max(axis=1)
    return df


def _generate_calendar(days: list[date]) -> pd.DataFrame:
    return pd.DataFrame({"date": days, "is_open": np.ones(len(days), dtype="int8")})


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Seed synthetic stock data")
    parser.add_argument("--n-stocks", type=int, default=30)
    parser.add_argument("--years", type=int, default=5)
    parser.add_argument("--out", default="data")
    args = parser.parse_args(argv)

    out_root = Path(args.out)
    processed = out_root / "processed"
    processed.mkdir(parents=True, exist_ok=True)

    end = date.today() - timedelta(days=1)
    start = end - timedelta(days=int(args.years * 365.25))
    days = _trading_days(start, end)
    print(f"trading days: {len(days)} ({days[0]} → {days[-1]})")

    stocks = _generate_codes(args.n_stocks)
    print(f"stocks: {len(stocks)}, industries: {len({s[1] for s in stocks})}")

    # 1. stock_basic
    basic = _generate_basic(stocks, list_date=start)
    write_full(basic, STOCK_BASIC, processed / "stock_basic.parquet")
    print(f"wrote stock_basic: {len(basic)} rows")

    # 2. calendar
    cal = _generate_calendar(days)
    atomic_write_parquet(cast_to_schema(cal, TRADING_CALENDAR), processed / "calendar.parquet")
    print(f"wrote calendar: {len(cal)} rows")

    # 3. kline (按 date 分区写)
    kline_root = processed / "kline_daily_qfq"
    big_panel = []
    for i, (code, industry, _) in enumerate(stocks):
        kdf = _generate_kline(code, industry, days, seed=100 + i)
        big_panel.append(kdf)
    panel = pd.concat(big_panel, ignore_index=True)
    print(f"kline rows: {len(panel)}")
    n = write_partitioned(panel, KLINE_DAILY_QFQ, kline_root)
    print(f"wrote kline (partitioned by date): {n} rows -> {kline_root}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
