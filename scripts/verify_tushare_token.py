"""验证 Tushare token 有效性 + 测试本期需要的 6 类接口是否可用。

用法：
    uv run python scripts/verify_tushare_token.py

注意：
- token 从 config/secrets.yaml 的 tushare.token 读取（与 src.settings 的约定一致）
- 本脚本只读，不写入项目数据目录
"""

from __future__ import annotations

import sys
from datetime import date, timedelta

from src.settings import get_settings


def _ok(label: str, n: int) -> None:
    print(f"  ✓ {label}: {n} 行")


def _fail(label: str, exc: Exception) -> None:
    print(f"  ✗ {label}: {exc.__class__.__name__}: {exc}")


def main() -> int:
    token = get_settings().tushare.token
    if not token:
        print("ERROR: 未在 config/secrets.yaml 找到 tushare.token")
        return 2

    print(f"Token: {token[:8]}...{token[-4:]} (len={len(token)})")

    try:
        import tushare as ts
    except ImportError:
        print("ERROR: tushare 未安装；运行 `uv add tushare`")
        return 2

    ts.set_token(token)
    pro = ts.pro_api()

    end = date.today()
    start = end - timedelta(days=30)
    end_s = end.strftime("%Y%m%d")
    start_s = start.strftime("%Y%m%d")

    failures = 0
    print("\n[1/6] stock_basic（股票基础信息，对应 fetch_stock_basic）")
    try:
        df = pro.stock_basic(exchange="", list_status="L",
                             fields="ts_code,symbol,name,area,industry,list_date")
        _ok("stock_basic", len(df))
        print(f"     样例: {df.iloc[0].to_dict() if len(df) else '空'}")
    except Exception as exc:
        _fail("stock_basic", exc)
        failures += 1

    print("\n[2/6] trade_cal（交易日历，对应 fetch_calendar）")
    try:
        df = pro.trade_cal(exchange="SSE", start_date=start_s, end_date=end_s)
        _ok("trade_cal", len(df))
    except Exception as exc:
        _fail("trade_cal", exc)
        failures += 1

    print("\n[3/6] pro_bar 日线 + 前复权（对应 fetch_kline_daily）")
    try:
        df = ts.pro_bar(ts_code="600519.SH", adj="qfq", freq="D",
                        start_date=start_s, end_date=end_s)
        _ok("pro_bar(600519.SH qfq daily)", len(df) if df is not None else 0)
        if df is not None and len(df):
            print(f"     字段: {list(df.columns)}")
    except Exception as exc:
        _fail("pro_bar", exc)
        failures += 1

    print("\n[4/6] fina_indicator（财务指标，对应 fetch_financial_report）")
    try:
        df = pro.fina_indicator(ts_code="600519.SH")
        _ok("fina_indicator(600519.SH)", len(df) if df is not None else 0)
    except Exception as exc:
        _fail("fina_indicator", exc)
        failures += 1

    print("\n[5/6] moneyflow_hsgt（北向资金，对应 fetch_north_money）")
    try:
        df = pro.moneyflow_hsgt(start_date=start_s, end_date=end_s)
        _ok("moneyflow_hsgt", len(df) if df is not None else 0)
    except Exception as exc:
        _fail("moneyflow_hsgt", exc)
        failures += 1

    print("\n[6/6] top_list（龙虎榜，对应 fetch_dragon_tiger）")
    try:
        # top_list 必须按单日查询；取最近一个工作日
        probe = end
        for _ in range(7):
            probe -= timedelta(days=1)
            if probe.weekday() < 5:
                break
        df = pro.top_list(trade_date=probe.strftime("%Y%m%d"))
        _ok(f"top_list({probe})", len(df) if df is not None else 0)
    except Exception as exc:
        _fail("top_list", exc)
        failures += 1

    print(f"\n结果：{6 - failures}/6 通过")
    if failures:
        print("提示：部分接口失败可能是积分不足，去 https://tushare.pro/user/info 查看权限")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
