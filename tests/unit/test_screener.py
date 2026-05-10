"""单元测试：信号聚合 + 风控过滤 + 排序 + watchlist。"""

from __future__ import annotations

from datetime import date
from typing import Any

import pandas as pd

from src.risk.filters import filter_candidates
from src.screener.aggregator import AggregatedSignal, aggregate
from src.screener.ranker import rank_with_industry_diversity
from src.screener.watchlist import build_watchlist, render_markdown
from src.strategies.base import Signal, SignalSet


def _make_set(name: str, signals: list[Signal], as_of: date = date(2025, 5, 9)) -> SignalSet:
    return SignalSet(
        strategy_name=name,
        strategy_version="0.1.0",
        as_of=as_of,
        signals=signals,
        params_hash="abc123",
    )


# ---------------------------------------------------------------------------
# aggregator
# ---------------------------------------------------------------------------


def test_aggregate_single_strategy() -> None:
    sset = _make_set("s1", [Signal("600519", "buy", 80, {})])
    result = aggregate([sset])
    assert len(result) == 1
    assert result[0].code == "600519"
    assert result[0].score == 80


def test_aggregate_multiple_strategies_weighted() -> None:
    sets = [
        _make_set("s1", [Signal("600519", "buy", 80, {})]),
        _make_set("s2", [Signal("600519", "buy", 60, {})]),
    ]
    result = aggregate(sets, weights={"s1": 1.0, "s2": 1.0})
    # 等权：(80+60)/2 = 70
    assert result[0].score == 70
    assert "s1" in result[0].voted_by and "s2" in result[0].voted_by


def test_aggregate_min_strategies_voted() -> None:
    sets = [
        _make_set("s1", [Signal("600519", "buy", 80, {})]),
    ]
    # 要求至少 2 个策略看好
    assert aggregate(sets, min_strategies_voted=2) == []


def test_aggregate_sell_signal_kicks_out() -> None:
    sets = [
        _make_set("s1", [Signal("600519", "buy", 80, {})]),
        _make_set("s2", [Signal("600519", "sell", 60, {})]),
    ]
    # 任一策略 sell -> 出局
    assert aggregate(sets) == []


def test_aggregate_sorts_by_score() -> None:
    sets = [
        _make_set(
            "s1",
            [
                Signal("000001", "buy", 50, {}),
                Signal("600519", "buy", 90, {}),
                Signal("000002", "buy", 70, {}),
            ],
        )
    ]
    result = aggregate(sets)
    assert [r.code for r in result] == ["600519", "000002", "000001"]


# ---------------------------------------------------------------------------
# risk filter
# ---------------------------------------------------------------------------


def _basic() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "code": "600519",
                "name": "贵州茅台",
                "status": "normal",
                "list_date": date(2001, 8, 27),
                "industry_l1": "食品饮料",
            },
            {
                "code": "000001",
                "name": "ST 公司",
                "status": "normal",
                "list_date": date(2001, 1, 1),
                "industry_l1": "金融",
            },
            {
                "code": "300999",
                "name": "新股 X",
                "status": "normal",
                "list_date": date(2025, 4, 1),
                "industry_l1": "电子",
            },
        ]
    )


def _candidates(codes: list[str]) -> list[AggregatedSignal]:
    return [
        AggregatedSignal(
            code=c, score=80, voted_by=["s1"], actions={"s1": "buy"}, reasons={"s1": {}}
        )
        for c in codes
    ]


def test_filter_excludes_st(loader_3stock: Any = None) -> None:
    cands = _candidates(["600519", "000001"])
    passed, results = filter_candidates(cands, as_of=date(2025, 5, 9), basic=_basic())
    codes = [c.code for c in passed]
    assert "600519" in codes
    assert "000001" not in codes
    # 找到 000001 的失败原因
    bad = next(r for r in results if r.code == "000001")
    assert "st" in bad.reasons


def test_filter_excludes_new_listing() -> None:
    cands = _candidates(["600519", "300999"])
    passed, _ = filter_candidates(
        cands, as_of=date(2025, 5, 9), basic=_basic(), min_days_listed=60
    )
    assert "300999" not in [c.code for c in passed]


def test_filter_excludes_low_liquidity() -> None:
    cands = _candidates(["600519"])
    liq = pd.Series({"600519": 1_000_000.0})  # 100 万 < 5000 万阈值
    passed, results = filter_candidates(
        cands, as_of=date(2025, 5, 9), basic=_basic(), liquidity=liq, min_liquidity=5e7
    )
    assert passed == []
    assert any("low_liquidity" in r for r in results[0].reasons)


# ---------------------------------------------------------------------------
# ranker
# ---------------------------------------------------------------------------


def test_ranker_industry_diversity() -> None:
    cands = [
        AggregatedSignal(c, score=100 - i, voted_by=["s"], actions={}, reasons={})
        for i, c in enumerate(["A", "B", "C", "D", "E", "F", "G"])
    ]
    industry_map = {"A": "食品", "B": "食品", "C": "食品", "D": "食品", "E": "电子", "F": "电子", "G": "金融"}
    ranked = rank_with_industry_diversity(
        cands, industry_map=industry_map, top_n=10, industry_max_picks=2
    )
    # 食品最多 2 只
    assert sum(1 for c in ranked if industry_map[c.code] == "食品") == 2
    # 电子最多 2 只
    assert sum(1 for c in ranked if industry_map[c.code] == "电子") == 2
    # 总数 = 2 + 2 + 1 = 5
    assert len(ranked) == 5


def test_ranker_top_n_caps() -> None:
    cands = _candidates([str(i) for i in range(50)])
    ranked = rank_with_industry_diversity(cands, industry_map={}, top_n=5)
    assert len(ranked) == 5


# ---------------------------------------------------------------------------
# watchlist 整体
# ---------------------------------------------------------------------------


def test_build_watchlist_end_to_end() -> None:
    sets = [
        _make_set("s1", [Signal("600519", "buy", 90, {"x": 1})]),
        _make_set("s2", [Signal("600519", "buy", 70, {"y": 2})]),
    ]
    wl = build_watchlist(
        signal_sets=sets,
        as_of=date(2025, 5, 9),
        basic=_basic(),
        weights={"s1": 1.0, "s2": 1.0},
        top_n=10,
    )
    assert len(wl.items) == 1
    assert wl.items[0].code == "600519"
    # 解释含 "score=" 这种通用模板
    assert "score" in wl.explanations["600519"]


def test_build_watchlist_excludes_st() -> None:
    sets = [_make_set("s1", [Signal("000001", "buy", 90, {})])]
    wl = build_watchlist(
        signal_sets=sets,
        as_of=date(2025, 5, 9),
        basic=_basic(),
        top_n=10,
    )
    # 000001 是 ST，应被过滤
    assert wl.items == []


def test_render_markdown_contains_codes() -> None:
    sets = [_make_set("s1", [Signal("600519", "buy", 90, {})])]
    wl = build_watchlist(
        signal_sets=sets,
        as_of=date(2025, 5, 9),
        basic=_basic(),
        top_n=10,
    )
    md = render_markdown(wl)
    assert "600519" in md
    assert "每日关注列表" in md
