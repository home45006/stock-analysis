"""校验框架核心：规则、注册器、执行器。"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from enum import Enum

import pandas as pd


class Severity(str, Enum):  # noqa: UP042 - keep str+Enum for json serialization compat
    HARD = "HARD"
    SOFT = "SOFT"
    INFO = "INFO"


@dataclass(frozen=True)
class Violation:
    """单条规则违规记录。"""

    rule_id: str
    severity: Severity
    message: str
    sample: pd.DataFrame | None = None  # 命中样本（可空）

    def __str__(self) -> str:
        return f"[{self.severity.value}] {self.rule_id}: {self.message}"


@dataclass
class ValidationResult:
    """校验结果汇总。"""

    schema: str
    violations: list[Violation] = field(default_factory=list)

    @property
    def hard(self) -> list[Violation]:
        return [v for v in self.violations if v.severity is Severity.HARD]

    @property
    def soft(self) -> list[Violation]:
        return [v for v in self.violations if v.severity is Severity.SOFT]

    @property
    def info(self) -> list[Violation]:
        return [v for v in self.violations if v.severity is Severity.INFO]

    @property
    def ok(self) -> bool:
        """所有 HARD 规则通过则视为 ok。"""
        return not self.hard

    def add(self, v: Violation) -> None:
        self.violations.append(v)

    def summary(self) -> str:
        return (
            f"schema={self.schema} hard={len(self.hard)} "
            f"soft={len(self.soft)} info={len(self.info)}"
        )


# ---------------------------------------------------------------------------
# 规则
# ---------------------------------------------------------------------------

CheckFn = Callable[[pd.DataFrame], Violation | None]


@dataclass(frozen=True)
class ValidationRule:
    """单条校验规则。``check`` 命中违规时返回 Violation，无问题返回 None。"""

    schema: str
    rule_id: str
    severity: Severity
    description: str
    check: CheckFn

    def __call__(self, df: pd.DataFrame) -> Violation | None:
        return self.check(df)


# ---------------------------------------------------------------------------
# 注册表 + 装饰器
# ---------------------------------------------------------------------------


registry: dict[str, list[ValidationRule]] = {}


def register_rule(
    schema: str,
    rule_id: str,
    severity: Severity,
    description: str = "",
) -> Callable[[CheckFn], CheckFn]:
    """规则注册装饰器。"""

    def decorator(fn: CheckFn) -> CheckFn:
        rule = ValidationRule(
            schema=schema,
            rule_id=rule_id,
            severity=severity,
            description=description or fn.__doc__ or "",
            check=fn,
        )
        registry.setdefault(schema, []).append(rule)
        return fn

    return decorator


# ---------------------------------------------------------------------------
# 执行器
# ---------------------------------------------------------------------------


def validate(df: pd.DataFrame, *, schema_name: str) -> ValidationResult:
    """对一个 DataFrame 跑指定 schema 的全部规则。"""
    result = ValidationResult(schema=schema_name)
    rules = registry.get(schema_name, [])
    if not rules:
        return result
    for rule in rules:
        try:
            v = rule(df)
        except Exception as exc:  # noqa: BLE001
            v = Violation(
                rule_id=rule.rule_id,
                severity=Severity.HARD,
                message=f"rule raised exception: {exc}",
            )
        if v is not None:
            result.add(v)
    return result


# ---------------------------------------------------------------------------
# Validator 类（更方便的 OO 入口）
# ---------------------------------------------------------------------------


class Validator:
    """对单一 schema 做反复校验时使用。"""

    def __init__(self, schema_name: str) -> None:
        self.schema_name = schema_name

    def run(self, df: pd.DataFrame) -> ValidationResult:
        return validate(df, schema_name=self.schema_name)


__all__ = [
    "Severity",
    "ValidationResult",
    "ValidationRule",
    "Validator",
    "Violation",
    "register_rule",
    "registry",
    "validate",
]
