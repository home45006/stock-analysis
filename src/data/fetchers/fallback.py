"""双源容灾 Fetcher：主源失败时透明切换备源。

设计要点（详见 feature/DUAL_SOURCE_FETCHER.md §5.3）：
    - 每个抓取方法独立判定降级，主源单个接口失败不影响其他接口
    - 主源 retry 用尽（被基类 ``retry_with_backoff`` 抛出 ``FetcherError``）才降级
    - ``FetcherRateLimitError`` 立即降级（不再 retry）
    - 数据合法但为空 DataFrame **不**降级（视为业务上确实无数据）
    - 主备同时失败 → 抛 ``FetcherError``，附完整异常链
    - 降级事件写 ``data/audit/fallback_events.jsonl``，便于监控告警
"""

from __future__ import annotations

import json
import threading
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import pandas as pd
from loguru import logger

from src.data.fetcher import Fetcher
from src.exceptions import FetcherError, FetcherRateLimitError
from src.settings import FetcherConfig, get_settings

_AUDIT_FILENAME = "fallback_events.jsonl"


# ---------------------------------------------------------------------------
# 统计 / 审计
# ---------------------------------------------------------------------------


@dataclass
class FallbackStats:
    """内存计数器：监控降级频率。线程安全。"""

    primary_success: dict[str, int] = field(default_factory=lambda: defaultdict(int))
    backup_success: dict[str, int] = field(default_factory=lambda: defaultdict(int))
    fallback_count: dict[str, int] = field(default_factory=lambda: defaultdict(int))
    total_failure: dict[str, int] = field(default_factory=lambda: defaultdict(int))
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def record_success(self, method: str, *, source: str) -> None:
        with self._lock:
            if source == "primary":
                self.primary_success[method] += 1
            else:
                self.backup_success[method] += 1

    def record_fallback(self, method: str) -> None:
        with self._lock:
            self.fallback_count[method] += 1

    def record_total_failure(self, method: str) -> None:
        with self._lock:
            self.total_failure[method] += 1

    def snapshot(self) -> dict[str, dict[str, int]]:
        with self._lock:
            return {
                "primary_success": dict(self.primary_success),
                "backup_success": dict(self.backup_success),
                "fallback_count": dict(self.fallback_count),
                "total_failure": dict(self.total_failure),
            }


def _audit_path() -> Path:
    """``data/audit/fallback_events.jsonl`` 的绝对路径，目录不存在时自动建。"""
    audit_dir = get_settings().data.audit
    audit_dir.mkdir(parents=True, exist_ok=True)
    return audit_dir / _AUDIT_FILENAME


def _audit_event(method: str, *, status: str, **extras: Any) -> None:
    """追加一条 jsonl 审计事件。永不抛异常（审计失败不能影响主流程）。"""
    record = {
        "ts": datetime.now(UTC).isoformat(),
        "method": method,
        "status": status,
        **extras,
    }
    try:
        with _audit_path().open("a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")
    except Exception as exc:  # pragma: no cover - 审计不应阻断主流程
        logger.warning("audit write failed: {}", exc)


# ---------------------------------------------------------------------------
# FallbackFetcher
# ---------------------------------------------------------------------------


class FallbackFetcher(Fetcher):
    """主源 + 备源的双源 Fetcher。

    构造参数：
        primary: 主数据源（生产推荐 TushareFetcher）
        backup:  备数据源（生产推荐 AKShareFetcher）

    note: ``Fetcher.__init__`` 会创建一个本类自身的限速器，但本类**不**直接调外部 API，
    所有限速由 primary/backup 各自的 ``self._call`` 负责。本类的限速器留作未来扩展。
    """

    def __init__(
        self,
        primary: Fetcher,
        backup: Fetcher,
        *,
        config: FetcherConfig | None = None,
    ) -> None:
        super().__init__(config=config)
        if primary is backup:
            raise ValueError("primary 与 backup 不能是同一个 Fetcher 实例")
        self._primary = primary
        self._backup = backup
        self.stats = FallbackStats()

    # ---- 内部委托 --------------------------------------------------------

    def _delegate(
        self,
        method_name: str,
        args: tuple[Any, ...] = (),
        kwargs: dict[str, Any] | None = None,
        *,
        context: str = "",
    ) -> pd.DataFrame:
        """先调主源，失败则调备源。"""
        kwargs = kwargs or {}
        primary_fn: Callable[..., pd.DataFrame] = getattr(self._primary, method_name)
        backup_fn: Callable[..., pd.DataFrame] = getattr(self._backup, method_name)

        try:
            df = primary_fn(*args, **kwargs)
            self.stats.record_success(method_name, source="primary")
            return df
        except (FetcherError, FetcherRateLimitError) as primary_exc:
            self.stats.record_fallback(method_name)
            logger.warning(
                "primary {} failed{}: {}; falling back to backup",
                method_name,
                f"[{context}]" if context else "",
                primary_exc,
            )
            try:
                df = backup_fn(*args, **kwargs)
                self.stats.record_success(method_name, source="backup")
                _audit_event(
                    method_name,
                    status="fallback_ok",
                    context=context,
                    primary_error=f"{type(primary_exc).__name__}: {primary_exc}",
                )
                return df
            except Exception as backup_exc:
                self.stats.record_total_failure(method_name)
                _audit_event(
                    method_name,
                    status="both_failed",
                    context=context,
                    primary_error=f"{type(primary_exc).__name__}: {primary_exc}",
                    backup_error=f"{type(backup_exc).__name__}: {backup_exc}",
                )
                raise FetcherError(
                    f"primary 与 backup 同时失败 [{method_name}]: "
                    f"primary={primary_exc}; backup={backup_exc}"
                ) from backup_exc

    # ---- Fetcher 接口实现 ------------------------------------------------

    def fetch_kline_daily(
        self,
        code: str,
        start: date,
        end: date,
        *,
        adjust: str = "qfq",
    ) -> pd.DataFrame:
        return self._delegate(
            "fetch_kline_daily",
            args=(code, start, end),
            kwargs={"adjust": adjust},
            context=f"code={code}",
        )

    def fetch_stock_basic(self) -> pd.DataFrame:
        return self._delegate("fetch_stock_basic")

    def fetch_calendar(self, start: date, end: date) -> pd.DataFrame:
        return self._delegate(
            "fetch_calendar",
            args=(start, end),
            context=f"{start}~{end}",
        )

    def fetch_financial_report(self, code: str) -> pd.DataFrame:
        return self._delegate(
            "fetch_financial_report",
            args=(code,),
            context=f"code={code}",
        )

    def fetch_north_money(self, start: date, end: date) -> pd.DataFrame:
        return self._delegate(
            "fetch_north_money",
            args=(start, end),
            context=f"{start}~{end}",
        )

    def fetch_dragon_tiger(self, start: date, end: date) -> pd.DataFrame:
        return self._delegate(
            "fetch_dragon_tiger",
            args=(start, end),
            context=f"{start}~{end}",
        )


__all__ = ["FallbackFetcher", "FallbackStats"]
