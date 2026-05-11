"""单元测试：TushareFetcher 字段归一化与 code 转换。

不打网络：mock tushare 返回固定 fixture，验证字段映射、单位换算、
code/date 类型转换。完整契约测试参见 feature/DUAL_SOURCE_FETCHER.md §5.2。
"""

from __future__ import annotations

import sys
import types
from datetime import date
from unittest.mock import MagicMock

import pandas as pd
import pytest

from src.data.fetchers.tushare import (
    _from_tushare_code,
    _normalize_tushare_basic,
    _normalize_tushare_calendar,
    _normalize_tushare_dragon,
    _normalize_tushare_kline,
    _normalize_tushare_north,
    _to_tushare_code,
)
from src.exceptions import FetcherError

# ---------------------------------------------------------------------------
# code 转换
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "code,expected",
    [
        ("600000", "600000.SH"),  # 沪市主板
        ("688981", "688981.SH"),  # 科创板
        ("900901", "900901.SH"),  # B 股（沪）
        ("000001", "000001.SZ"),  # 深市主板
        ("002594", "002594.SZ"),  # 中小板
        ("300750", "300750.SZ"),  # 创业板
        ("200012", "200012.SZ"),  # B 股（深）
        ("430090", "430090.BJ"),  # 北交所
        ("832000", "832000.BJ"),  # 北交所
    ],
)
def test_to_tushare_code_routes_exchange(code: str, expected: str) -> None:
    assert _to_tushare_code(code) == expected


@pytest.mark.parametrize("bad", ["", "60000", "6000000", "abc123", "60000A"])
def test_to_tushare_code_rejects_invalid(bad: str) -> None:
    with pytest.raises(ValueError):
        _to_tushare_code(bad)


def test_from_tushare_code_strips_suffix() -> None:
    assert _from_tushare_code("600000.SH") == "600000"
    assert _from_tushare_code("000001.SZ") == "000001"


# ---------------------------------------------------------------------------
# kline 归一化
# ---------------------------------------------------------------------------


def _ts_kline_fixture() -> pd.DataFrame:
    """模拟 ts.pro_bar 返回（取自真实接口字段）。"""
    return pd.DataFrame(
        [
            {
                "ts_code": "600519.SH",
                "trade_date": "20260106",
                "open": 1700.0,
                "high": 1720.0,
                "low": 1695.0,
                "close": 1710.0,
                "pre_close": 1690.0,
                "change": 20.0,
                "pct_chg": 1.18,  # 单位 %
                "vol": 50000,  # 手
                "amount": 8550000.0,  # 千元 → 实际 8550000 千元 = 85.5 亿元
            },
            {
                "ts_code": "600519.SH",
                "trade_date": "20260105",
                "open": 1685.0,
                "high": 1695.0,
                "low": 1680.0,
                "close": 1690.0,
                "pre_close": 1688.0,
                "change": 2.0,
                "pct_chg": 0.12,
                "vol": 30000,
                "amount": 5070000.0,
            },
        ]
    )


def test_normalize_kline_field_mapping() -> None:
    df = _normalize_tushare_kline(_ts_kline_fixture(), "600519")
    assert list(df.columns) == [
        "date", "code", "open", "high", "low", "close",
        "volume", "amount", "turnover", "pct_change",
    ]


def test_normalize_kline_date_ascending() -> None:
    df = _normalize_tushare_kline(_ts_kline_fixture(), "600519")
    assert df["date"].tolist() == [date(2026, 1, 5), date(2026, 1, 6)]
    assert all(isinstance(d, date) for d in df["date"])


def test_normalize_kline_unit_amount_to_yuan() -> None:
    """Tushare amount 单位是千元，归一化后应为元（× 1000）。"""
    df = _normalize_tushare_kline(_ts_kline_fixture(), "600519")
    # 第一行原值 8550000 千元 → 8.55e9 元
    row = df[df["date"] == date(2026, 1, 6)].iloc[0]
    assert row["amount"] == pytest.approx(8_550_000_000.0)


def test_normalize_kline_pct_change_to_decimal() -> None:
    """Tushare pct_chg 单位是 %，归一化后应为小数（÷ 100）。"""
    df = _normalize_tushare_kline(_ts_kline_fixture(), "600519")
    row = df[df["date"] == date(2026, 1, 6)].iloc[0]
    assert row["pct_change"] == pytest.approx(0.0118)


def test_normalize_kline_volume_int64() -> None:
    df = _normalize_tushare_kline(_ts_kline_fixture(), "600519")
    assert df["volume"].dtype.name == "int64"


def test_normalize_kline_code_overrides_ts_code() -> None:
    df = _normalize_tushare_kline(_ts_kline_fixture(), "600519")
    # 项目内部用 6 位代码，不要 .SH 后缀
    assert (df["code"] == "600519").all()


def test_normalize_kline_turnover_filled_when_missing() -> None:
    df = _normalize_tushare_kline(_ts_kline_fixture(), "600519")
    assert "turnover" in df.columns
    assert df["turnover"].isna().all()


def test_normalize_kline_empty_returns_canonical_columns() -> None:
    df = _normalize_tushare_kline(pd.DataFrame(), "600000")
    assert list(df.columns) == [
        "date", "code", "open", "high", "low", "close",
        "volume", "amount", "turnover", "pct_change",
    ]
    assert len(df) == 0


def test_normalize_kline_none_returns_canonical_columns() -> None:
    df = _normalize_tushare_kline(None, "600000")  # type: ignore[arg-type]
    assert len(df) == 0


# ---------------------------------------------------------------------------
# stock_basic 归一化
# ---------------------------------------------------------------------------


def test_normalize_basic_uses_symbol_when_present() -> None:
    src = pd.DataFrame(
        [
            {"ts_code": "000001.SZ", "symbol": "000001", "name": "平安银行",
             "area": "深圳", "industry": "银行", "list_date": "19910403"},
            {"ts_code": "600519.SH", "symbol": "600519", "name": "贵州茅台",
             "area": "贵州", "industry": "白酒", "list_date": "20010827"},
        ]
    )
    df = _normalize_tushare_basic(src)
    assert list(df.columns) == ["code", "name"]
    assert df["code"].tolist() == ["000001", "600519"]
    assert df["name"].tolist() == ["平安银行", "贵州茅台"]


def test_normalize_basic_falls_back_to_ts_code() -> None:
    src = pd.DataFrame([{"ts_code": "600519.SH", "name": "贵州茅台"}])
    df = _normalize_tushare_basic(src)
    assert df["code"].iloc[0] == "600519"


def test_normalize_basic_empty() -> None:
    df = _normalize_tushare_basic(pd.DataFrame())
    assert list(df.columns) == ["code", "name"]
    assert len(df) == 0


# ---------------------------------------------------------------------------
# trade_cal 归一化
# ---------------------------------------------------------------------------


def test_normalize_calendar_only_open_days() -> None:
    src = pd.DataFrame(
        [
            {"exchange": "SSE", "cal_date": "20260101", "is_open": 0},  # 元旦
            {"exchange": "SSE", "cal_date": "20260105", "is_open": 1},
            {"exchange": "SSE", "cal_date": "20260106", "is_open": 1},
            {"exchange": "SSE", "cal_date": "20260110", "is_open": 0},  # 周末
        ]
    )
    df = _normalize_tushare_calendar(src, date(2026, 1, 1), date(2026, 1, 31))
    assert list(df.columns) == ["date", "is_open"]
    assert df["date"].tolist() == [date(2026, 1, 5), date(2026, 1, 6)]
    assert (df["is_open"] == 1).all()


def test_normalize_calendar_filters_by_range() -> None:
    src = pd.DataFrame(
        [
            {"exchange": "SSE", "cal_date": "20251229", "is_open": 1},
            {"exchange": "SSE", "cal_date": "20260105", "is_open": 1},
            {"exchange": "SSE", "cal_date": "20260606", "is_open": 1},
        ]
    )
    df = _normalize_tushare_calendar(src, date(2026, 1, 1), date(2026, 5, 30))
    assert df["date"].tolist() == [date(2026, 1, 5)]


# ---------------------------------------------------------------------------
# moneyflow_hsgt 归一化
# ---------------------------------------------------------------------------


def test_normalize_north_filters_range() -> None:
    src = pd.DataFrame(
        [
            {"trade_date": "20260105", "north_money": 5000.0},
            {"trade_date": "20260106", "north_money": -2000.0},
            {"trade_date": "20260201", "north_money": 1000.0},
        ]
    )
    df = _normalize_tushare_north(src, date(2026, 1, 1), date(2026, 1, 31))
    assert df["date"].tolist() == [date(2026, 1, 5), date(2026, 1, 6)]


# ---------------------------------------------------------------------------
# top_list 归一化
# ---------------------------------------------------------------------------


def test_normalize_dragon_adds_date_and_code() -> None:
    src = pd.DataFrame(
        [
            {"trade_date": "20260106", "ts_code": "600519.SH", "name": "贵州茅台",
             "net_amount": 1.2e8, "reason": "日涨幅 7%"},
        ]
    )
    df = _normalize_tushare_dragon(src)
    assert df["date"].iloc[0] == date(2026, 1, 6)
    assert df["code"].iloc[0] == "600519"


# ---------------------------------------------------------------------------
# Fetcher 行为：构造 + token 校验 + rate-limit error 转换
# ---------------------------------------------------------------------------


def _install_fake_tushare(monkeypatch: pytest.MonkeyPatch, **method_returns: object) -> MagicMock:
    """注入一个假的 tushare 模块到 sys.modules，返回 mock pro_api。"""
    fake_pro = MagicMock()
    for name, ret in method_returns.items():
        if isinstance(ret, Exception):
            getattr(fake_pro, name).side_effect = ret
        else:
            getattr(fake_pro, name).return_value = ret
    fake_ts = types.ModuleType("tushare")
    fake_ts.set_token = MagicMock()  # type: ignore[attr-defined]
    fake_ts.pro_api = MagicMock(return_value=fake_pro)  # type: ignore[attr-defined]
    fake_ts.pro_bar = method_returns.get("pro_bar", MagicMock())  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "tushare", fake_ts)
    return fake_pro


def test_fetcher_requires_token(monkeypatch: pytest.MonkeyPatch) -> None:
    _install_fake_tushare(monkeypatch)
    from src.data.fetchers import tushare as ts_mod

    fake_settings = MagicMock()
    fake_settings.tushare.token = None
    monkeypatch.setattr(ts_mod, "get_settings", lambda: fake_settings)

    with pytest.raises(FetcherError, match="token 缺失"):
        ts_mod.TushareFetcher(token=None)


def test_fetcher_constructs_with_explicit_token(monkeypatch: pytest.MonkeyPatch) -> None:
    fake_pro = _install_fake_tushare(monkeypatch, stock_basic=pd.DataFrame())
    from src.data.fetchers.tushare import TushareFetcher

    fetcher = TushareFetcher(token="dummy-token")
    assert fetcher._pro is fake_pro
