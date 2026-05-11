"""Tushare Pro 数据源实现。

token 来源（优先级从高到低）：
    1. 显式构造参数 ``token=...``（测试用）
    2. ``get_settings().tushare.token``（YAML/env）

字段口径与 AKShareFetcher 完全对齐（见 feature/DUAL_SOURCE_FETCHER.md §5.2）。
"""

from __future__ import annotations

from datetime import date, timedelta

import pandas as pd

from src.data.fetcher import Fetcher
from src.exceptions import FetcherError, FetcherRateLimitError
from src.settings import FetcherConfig, get_settings

# ---------------------------------------------------------------------------
# 工具函数
# ---------------------------------------------------------------------------


def _to_tushare_code(code: str) -> str:
    """``600000`` → ``600000.SH`` / ``000001`` → ``000001.SZ`` / ``430xxx`` → ``.BJ``。

    上交所：6/68/9 开头
    深交所：0/3/2 开头
    北交所：4/8 开头（不含 6 系）
    """
    if not code or len(code) != 6 or not code.isdigit():
        raise ValueError(f"非法 A 股代码：{code!r}（应为 6 位数字）")
    head = code[0]
    if head in {"6", "9"} or code.startswith("68"):
        suffix = "SH"
    elif head in {"0", "2", "3"}:
        suffix = "SZ"
    elif head in {"4", "8"}:
        suffix = "BJ"
    else:
        raise ValueError(f"无法识别交易所归属：{code!r}")
    return f"{code}.{suffix}"


def _from_tushare_code(ts_code: str) -> str:
    """``600000.SH`` → ``600000``。"""
    return ts_code.split(".")[0]


# ---------------------------------------------------------------------------
# 字段归一化（详见 feature/DUAL_SOURCE_FETCHER.md §5.2）
# ---------------------------------------------------------------------------


_KLINE_COLS = ["date", "code", "open", "high", "low", "close",
               "volume", "amount", "turnover", "pct_change"]


def _normalize_tushare_kline(df: pd.DataFrame, code: str) -> pd.DataFrame:
    """``pro_bar`` 的列：ts_code, trade_date, open, high, low, close,
    pre_close, change, pct_chg, vol, amount。

    单位换算：
        - vol: 手 → 与 AK 一致，无需换算（int64）
        - amount: 千元 → 元（× 1000）
        - pct_chg: % → 小数（÷ 100）

    pro_bar 不直接返 turnover_rate；如缺失置 NaN，由上层另行抓取（daily_basic）。
    """
    if df is None or df.empty:
        return pd.DataFrame(columns=_KLINE_COLS)
    out = df.rename(
        columns={"trade_date": "date", "vol": "volume", "pct_chg": "pct_change"}
    ).copy()
    out["code"] = code
    out["date"] = pd.to_datetime(out["date"], format="%Y%m%d").dt.date
    out["volume"] = out["volume"].astype("int64")
    out["amount"] = out["amount"].astype(float) * 1000.0  # 千元 → 元
    out["pct_change"] = out["pct_change"].astype(float) / 100.0
    if "turnover" not in out.columns:
        out["turnover"] = pd.NA
    # 日期升序，与 AK 行为一致
    out = out.sort_values("date").reset_index(drop=True)
    return out.loc[:, _KLINE_COLS]


def _normalize_tushare_basic(df: pd.DataFrame) -> pd.DataFrame:
    """``stock_basic`` → 项目 schema (code, name, industry_l1, list_date, …)。"""
    if df is None or df.empty:
        return pd.DataFrame(
            columns=["code", "name", "industry_l1", "list_date"]
        )
    out = df.copy()
    if "symbol" in out.columns:
        out["code"] = out["symbol"]
    elif "ts_code" in out.columns:
        out["code"] = out["ts_code"].map(_from_tushare_code)
    if "industry" in out.columns:
        out["industry_l1"] = out["industry"]
    if "list_date" in out.columns:
        # Tushare 用 "YYYYMMDD" 字符串；下游 pd.to_datetime 可正确解析
        out["list_date"] = pd.to_datetime(
            out["list_date"], format="%Y%m%d", errors="coerce"
        ).dt.date
    keep = [c for c in ["code", "name", "industry_l1", "list_date"] if c in out.columns]
    return out.loc[:, keep]


def _normalize_tushare_calendar(df: pd.DataFrame, start: date, end: date) -> pd.DataFrame:
    """``trade_cal`` → (date, is_open)。仅保留 is_open=1，与 AK 行为一致。"""
    if df is None or df.empty:
        return pd.DataFrame(columns=["date", "is_open"])
    out = df.rename(columns={"cal_date": "date"}).copy()
    out["date"] = pd.to_datetime(out["date"], format="%Y%m%d").dt.date
    out = out[(out["date"] >= start) & (out["date"] <= end)]
    if "is_open" in out.columns:
        out = out[out["is_open"] == 1]
    out = out.assign(is_open=1).loc[:, ["date", "is_open"]]
    return out.sort_values("date").reset_index(drop=True)


def _normalize_tushare_north(df: pd.DataFrame, start: date, end: date) -> pd.DataFrame:
    """``moneyflow_hsgt`` → 加 date 字段并按区间过滤。

    本期保留 Tushare 原始字段（north_money 单位百万元），与 AK 单位（亿元）不一致。
    上层 storage 会保留两套口径，对账由 P6 处理。
    """
    if df is None or df.empty:
        return pd.DataFrame()
    out = df.rename(columns={"trade_date": "date"}).copy()
    out["date"] = pd.to_datetime(out["date"], format="%Y%m%d").dt.date
    out = out[(out["date"] >= start) & (out["date"] <= end)]
    return out.sort_values("date").reset_index(drop=True)


def _normalize_tushare_dragon(df: pd.DataFrame) -> pd.DataFrame:
    """``top_list`` 的 raw passthrough；trade_date 转 date 类型。"""
    if df is None or df.empty:
        return pd.DataFrame()
    out = df.copy()
    if "trade_date" in out.columns:
        out["date"] = pd.to_datetime(out["trade_date"], format="%Y%m%d").dt.date
    if "ts_code" in out.columns:
        out["code"] = out["ts_code"].map(_from_tushare_code)
    return out


# ---------------------------------------------------------------------------
# Fetcher 实现
# ---------------------------------------------------------------------------


def _is_rate_limit_error(exc: BaseException) -> bool:
    msg = str(exc).lower()
    keywords = ("每分钟", "每小时", "频率", "rate", "limit", "frequent", "超过")
    return any(k in str(exc) or k in msg for k in keywords)


class TushareFetcher(Fetcher):
    """Tushare Pro 数据源。

    需要 token（https://tushare.pro/user/token 获取）。本期所需接口对应积分：
        - stock_basic / trade_cal / pro_bar / moneyflow_hsgt / top_list: ~2000
        - fina_indicator: ~2000-5000（按官网最新口径）
    """

    def __init__(
        self,
        *,
        config: FetcherConfig | None = None,
        token: str | None = None,
    ) -> None:
        super().__init__(config=config)
        try:
            import tushare as ts
        except ImportError as exc:  # pragma: no cover - 环境相关
            raise FetcherError(
                "tushare 未安装；运行 `uv add tushare` 或换用其它 Fetcher"
            ) from exc

        token = token or get_settings().tushare.token
        if not token:
            raise FetcherError(
                "Tushare token 缺失；在 config/secrets.yaml 配置 tushare.token "
                "或设置环境变量 STOCK_TUSHARE__TOKEN"
            )
        ts.set_token(token)
        self._ts = ts
        self._pro = ts.pro_api()

    # 抓取方法 -------------------------------------------------------------

    def fetch_kline_daily(
        self,
        code: str,
        start: date,
        end: date,
        *,
        adjust: str = "qfq",
    ) -> pd.DataFrame:
        if start > end:
            raise ValueError(f"start ({start}) > end ({end})")
        ts_code = _to_tushare_code(code)
        adj_map = {"qfq": "qfq", "hfq": "hfq", "none": None}
        if adjust not in adj_map:
            raise ValueError(f"adjust 必须是 qfq/hfq/none，得到 {adjust!r}")
        adj = adj_map[adjust]

        def _do() -> pd.DataFrame:
            try:
                return self._ts.pro_bar(
                    ts_code=ts_code,
                    adj=adj,
                    freq="D",
                    start_date=start.strftime("%Y%m%d"),
                    end_date=end.strftime("%Y%m%d"),
                )
            except Exception as exc:
                if _is_rate_limit_error(exc):
                    raise FetcherRateLimitError(str(exc)) from exc
                raise

        df = self._call(f"ts_kline[{code}]", _do)
        return _normalize_tushare_kline(df, code)

    def fetch_stock_basic(self) -> pd.DataFrame:
        def _do() -> pd.DataFrame:
            try:
                return self._pro.stock_basic(
                    exchange="",
                    list_status="L",
                    fields="ts_code,symbol,name,area,industry,list_date",
                )
            except Exception as exc:
                if _is_rate_limit_error(exc):
                    raise FetcherRateLimitError(str(exc)) from exc
                raise

        df = self._call("ts_stock_basic", _do)
        return _normalize_tushare_basic(df)

    def fetch_calendar(self, start: date, end: date) -> pd.DataFrame:
        def _do() -> pd.DataFrame:
            try:
                return self._pro.trade_cal(
                    exchange="SSE",
                    start_date=start.strftime("%Y%m%d"),
                    end_date=end.strftime("%Y%m%d"),
                )
            except Exception as exc:
                if _is_rate_limit_error(exc):
                    raise FetcherRateLimitError(str(exc)) from exc
                raise

        df = self._call("ts_calendar", _do)
        return _normalize_tushare_calendar(df, start, end)

    def fetch_financial_report(self, code: str) -> pd.DataFrame:
        ts_code = _to_tushare_code(code)

        def _do() -> pd.DataFrame:
            try:
                return self._pro.fina_indicator(ts_code=ts_code)
            except Exception as exc:
                if _is_rate_limit_error(exc):
                    raise FetcherRateLimitError(str(exc)) from exc
                raise

        df = self._call(f"ts_financial[{code}]", _do)
        if df is None or df.empty:
            return pd.DataFrame()
        out = df.copy()
        out["code"] = code
        return out

    def fetch_north_money(self, start: date, end: date) -> pd.DataFrame:
        def _do() -> pd.DataFrame:
            try:
                return self._pro.moneyflow_hsgt(
                    start_date=start.strftime("%Y%m%d"),
                    end_date=end.strftime("%Y%m%d"),
                )
            except Exception as exc:
                if _is_rate_limit_error(exc):
                    raise FetcherRateLimitError(str(exc)) from exc
                raise

        df = self._call("ts_north_money", _do)
        return _normalize_tushare_north(df, start, end)

    def fetch_dragon_tiger(self, start: date, end: date) -> pd.DataFrame:
        # top_list 必须按单日查询；逐天循环聚合。
        # 限速由 self._call 内部的 TokenBucket 保护，循环内每次抓取都过限速。
        if start > end:
            raise ValueError(f"start ({start}) > end ({end})")

        frames: list[pd.DataFrame] = []
        cur = start
        while cur <= end:
            if cur.weekday() < 5:  # 跳过周末，节约调用
                day_str = cur.strftime("%Y%m%d")

                def _do(_d: str = day_str) -> pd.DataFrame:
                    try:
                        return self._pro.top_list(trade_date=_d)
                    except Exception as exc:
                        if _is_rate_limit_error(exc):
                            raise FetcherRateLimitError(str(exc)) from exc
                        raise

                day_df = self._call(f"ts_top_list[{day_str}]", _do)
                if day_df is not None and not day_df.empty:
                    frames.append(day_df)
            cur += timedelta(days=1)

        if not frames:
            return pd.DataFrame()
        return _normalize_tushare_dragon(pd.concat(frames, ignore_index=True))


__all__ = [
    "TushareFetcher",
    "_from_tushare_code",
    "_normalize_tushare_basic",
    "_normalize_tushare_calendar",
    "_normalize_tushare_dragon",
    "_normalize_tushare_kline",
    "_normalize_tushare_north",
    "_to_tushare_code",
]
