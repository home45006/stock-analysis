"""数据校验框架。

按 ``docs/03_data/DATA_QUALITY_RULES.md`` 实现 HARD/SOFT/INFO 三档规则。

调用入口：

    >>> from src.data.validator import validate
    >>> result = validate(df, schema_name="kline_daily_qfq")
    >>> result.ok  # HARD 全过为 True
"""

from __future__ import annotations

from src.data.validator.core import (
    Severity,
    ValidationResult,
    ValidationRule,
    Violation,
    register_rule,
    registry,
    validate,
)

# 注册各表规则（import 时自动注册）
from src.data.validator.rules import financial as _financial  # noqa: F401
from src.data.validator.rules import kline as _kline  # noqa: F401
from src.data.validator.rules import stock_basic as _stock_basic  # noqa: F401

__all__ = [
    "Severity",
    "ValidationResult",
    "ValidationRule",
    "Violation",
    "register_rule",
    "registry",
    "validate",
]
