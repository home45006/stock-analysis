"""AKShare 数据源实现。

akshare 是按需 import：实例化 ``AKShareFetcher`` 时才 import，
没装 akshare 的环境只要不实例化就不会报错。
"""

from __future__ import annotations

from datetime import date

import pandas as pd

from src.data.fetcher import Fetcher
from src.exceptions import FetcherError, FetcherRateLimitError
from src.settings import FetcherConfig


def _normalize_kline(df: pd.DataFrame) -> pd.DataFrame:
    """把 AKShare 返回的中文列名映射到项目字段。

    AKShare ``stock_zh_a_hist`` 列：日期 / 股票代码 / 开盘 / 收盘 / 最高 / 最低
    / 成交量 / 成交额 / 振幅 / 涨跌幅 / 涨跌额 / 换手率
    """
    if df.empty:
        return pd.DataFrame(
            columns=[
                "date",
                "open",
                "high",
                "low",
                "close",
                "volume",
                "amount",
                "turnover",
                "pct_change",
            ]
        )
    rename = {
        "日期": "date",
        "股票代码": "code",
        "开盘": "open",
        "收盘": "close",
        "最高": "high",
        "最低": "low",
        "成交量": "volume",
        "成交额": "amount",
        "换手率": "turnover",
        "涨跌幅": "pct_change",
    }
    df = df.rename(columns=rename)
    keep = [c for c in rename.values() if c in df.columns]
    df = df.loc[:, keep].copy()
    if "date" in df.columns:
        df["date"] = pd.to_datetime(df["date"]).dt.date
    if "volume" in df.columns:
        df["volume"] = df["volume"].astype("int64")
    if "turnover" in df.columns:
        df["turnover"] = df["turnover"].astype(float) / 100.0  # AKShare 单位是 %
    if "pct_change" in df.columns:
        df["pct_change"] = df["pct_change"].astype(float) / 100.0
    return df


class AKShareFetcher(Fetcher):
    """AKShare 数据源实现。

    akshare 在第一次方法调用时才 import；构造函数立刻 import 是为了快速失败。
    """

    def __init__(self, *, config: FetcherConfig | None = None) -> None:
        super().__init__(config=config)
        try:
            import akshare as ak
        except ImportError as exc:  # pragma: no cover - 环境相关
            raise FetcherError(
                "akshare not installed; run `uv add akshare` or use a different Fetcher"
            ) from exc
        self._ak = ak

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
        ak_adjust = "" if adjust == "none" else adjust

        def _do() -> pd.DataFrame:
            try:
                return self._ak.stock_zh_a_hist(
                    symbol=code,
                    period="daily",
                    start_date=start.strftime("%Y%m%d"),
                    end_date=end.strftime("%Y%m%d"),
                    adjust=ak_adjust,
                )
            except Exception as exc:
                msg = str(exc).lower()
                if "rate" in msg or "limit" in msg or "frequent" in msg:
                    raise FetcherRateLimitError(str(exc)) from exc
                raise

        df = self._call(f"kline[{code}]", _do)
        df = _normalize_kline(df)
        df["code"] = code
        return df

    def fetch_stock_basic(self) -> pd.DataFrame:
        def _do() -> pd.DataFrame:
            return self._ak.stock_info_a_code_name()

        df = self._call("stock_basic", _do)
        if df.empty:
            return pd.DataFrame(columns=["code", "name"])
        return df.rename(columns={"code": "code", "name": "name"}).copy()

    def fetch_calendar(self, start: date, end: date) -> pd.DataFrame:
        def _do() -> pd.DataFrame:
            return self._ak.tool_trade_date_hist_sina()

        df = self._call("calendar", _do)
        if df.empty:
            return pd.DataFrame(columns=["date", "is_open"])
        df = df.rename(columns={"trade_date": "date"}).copy()
        df["date"] = pd.to_datetime(df["date"]).dt.date
        df = df[(df["date"] >= start) & (df["date"] <= end)]
        df["is_open"] = 1
        return df

    def fetch_financial_report(self, code: str) -> pd.DataFrame:
        # AKShare 的财务接口分散，这里只做最小骨架
        def _do() -> pd.DataFrame:
            return self._ak.stock_financial_abstract(symbol=code)

        return self._call(f"financial[{code}]", _do)

    def fetch_north_money(self, start: date, end: date) -> pd.DataFrame:  # noqa: ARG002
        def _do() -> pd.DataFrame:
            return self._ak.stock_hsgt_hist_em(symbol="北向资金")

        df = self._call("north_money", _do)
        if df.empty:
            return pd.DataFrame()
        df = df.rename(columns={"日期": "date"})
        if "date" in df.columns:
            df["date"] = pd.to_datetime(df["date"]).dt.date
            df = df[(df["date"] >= start) & (df["date"] <= end)]
        return df

    def fetch_dragon_tiger(self, start: date, end: date) -> pd.DataFrame:
        def _do() -> pd.DataFrame:
            return self._ak.stock_lhb_detail_em(
                start_date=start.strftime("%Y%m%d"),
                end_date=end.strftime("%Y%m%d"),
            )

        df = self._call("dragon_tiger", _do)
        return df


__all__ = ["AKShareFetcher"]
