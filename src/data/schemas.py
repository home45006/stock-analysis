"""数据表的 pyarrow schema 定义。

每张表只允许在这里定义 schema；写盘前用 ``cast_to_schema`` 强制对齐。
字段定义来源：``docs/03_data/DATA_DICTIONARY.md``。
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd
import pyarrow as pa

from src.exceptions import StorageError


@dataclass(frozen=True)
class TableSchema:
    """对一张物理表的元数据。"""

    name: str
    schema: pa.Schema
    primary_key: tuple[str, ...]
    partition_cols: tuple[str, ...] = ()

    @property
    def columns(self) -> list[str]:
        return list(self.schema.names)


# ---------------------------------------------------------------------------
# 行情
# ---------------------------------------------------------------------------

KLINE_DAILY_QFQ = TableSchema(
    name="kline_daily_qfq",
    primary_key=("date", "code"),
    partition_cols=("date",),
    schema=pa.schema(
        [
            pa.field("date", pa.date32(), nullable=False),
            pa.field("code", pa.string(), nullable=False),
            pa.field("open", pa.float64(), nullable=False),
            pa.field("high", pa.float64(), nullable=False),
            pa.field("low", pa.float64(), nullable=False),
            pa.field("close", pa.float64(), nullable=False),
            pa.field("volume", pa.int64(), nullable=False),
            pa.field("amount", pa.float64(), nullable=False),
            pa.field("turnover", pa.float64(), nullable=True),
            pa.field("pct_change", pa.float64(), nullable=True),
            pa.field("is_trading", pa.int8(), nullable=False),
        ]
    ),
)


# ---------------------------------------------------------------------------
# 股票基本面（基础信息 + 财务）
# ---------------------------------------------------------------------------

STOCK_BASIC = TableSchema(
    name="stock_basic",
    primary_key=("code",),
    schema=pa.schema(
        [
            pa.field("code", pa.string(), nullable=False),
            pa.field("name", pa.string(), nullable=False),
            pa.field("exchange", pa.string(), nullable=False),
            pa.field("board", pa.string(), nullable=True),
            pa.field("industry_l1", pa.string(), nullable=True),
            pa.field("industry_l2", pa.string(), nullable=True),
            pa.field("industry_l3", pa.string(), nullable=True),
            pa.field("list_date", pa.date32(), nullable=True),
            pa.field("delist_date", pa.date32(), nullable=True),
            pa.field("status", pa.string(), nullable=False),
            pa.field("total_share", pa.int64(), nullable=True),
            pa.field("float_share", pa.int64(), nullable=True),
        ]
    ),
)


FINANCIAL_REPORT = TableSchema(
    name="financial",
    primary_key=("code", "period"),
    schema=pa.schema(
        [
            pa.field("code", pa.string(), nullable=False),
            pa.field("period", pa.string(), nullable=False),
            pa.field("ann_date", pa.date32(), nullable=False),
            pa.field("revenue", pa.float64(), nullable=True),
            pa.field("net_profit", pa.float64(), nullable=True),
            pa.field("op_profit", pa.float64(), nullable=True),
            pa.field("total_assets", pa.float64(), nullable=True),
            pa.field("total_liab", pa.float64(), nullable=True),
            pa.field("total_equity", pa.float64(), nullable=True),
            pa.field("op_cash_flow", pa.float64(), nullable=True),
            pa.field("eps", pa.float64(), nullable=True),
            pa.field("roe", pa.float64(), nullable=True),
        ]
    ),
)


# ---------------------------------------------------------------------------
# 资金面 / 北向 / 龙虎榜
# ---------------------------------------------------------------------------

NORTH_MONEY = TableSchema(
    name="north_money",
    primary_key=("date", "code"),
    partition_cols=("date",),
    schema=pa.schema(
        [
            pa.field("date", pa.date32(), nullable=False),
            pa.field("code", pa.string(), nullable=False),
            pa.field("hold_share", pa.int64(), nullable=False),
            pa.field("hold_market_value", pa.float64(), nullable=False),
            pa.field("hold_ratio", pa.float64(), nullable=True),
        ]
    ),
)


DRAGON_TIGER = TableSchema(
    name="dragon_tiger",
    primary_key=("date", "code"),
    partition_cols=("date",),
    schema=pa.schema(
        [
            pa.field("date", pa.date32(), nullable=False),
            pa.field("code", pa.string(), nullable=False),
            pa.field("reason", pa.string(), nullable=True),
            pa.field("buy_amount", pa.float64(), nullable=True),
            pa.field("sell_amount", pa.float64(), nullable=True),
            pa.field("net_amount", pa.float64(), nullable=True),
        ]
    ),
)


# ---------------------------------------------------------------------------
# 日历
# ---------------------------------------------------------------------------

TRADING_CALENDAR = TableSchema(
    name="calendar",
    primary_key=("date",),
    schema=pa.schema(
        [
            pa.field("date", pa.date32(), nullable=False),
            pa.field("is_open", pa.int8(), nullable=False),
        ]
    ),
)


# ---------------------------------------------------------------------------
# 因子
# ---------------------------------------------------------------------------


def factors_daily_schema(factor_names: list[str]) -> TableSchema:
    """因子宽表 schema 工厂——因子列名由调用方动态决定。"""
    fields = [
        pa.field("date", pa.date32(), nullable=False),
        pa.field("code", pa.string(), nullable=False),
    ]
    fields.extend(pa.field(name, pa.float64(), nullable=True) for name in factor_names)
    return TableSchema(
        name="factors_daily",
        primary_key=("date", "code"),
        partition_cols=("date",),
        schema=pa.schema(fields),
    )


# ---------------------------------------------------------------------------
# 信号
# ---------------------------------------------------------------------------

SIGNALS = TableSchema(
    name="signals",
    primary_key=("date", "code", "strategy"),
    partition_cols=("date",),
    schema=pa.schema(
        [
            pa.field("date", pa.date32(), nullable=False),
            pa.field("code", pa.string(), nullable=False),
            pa.field("strategy", pa.string(), nullable=False),
            pa.field("action", pa.string(), nullable=False),  # buy / sell / hold
            pa.field("score", pa.float64(), nullable=False),
            pa.field("reason", pa.string(), nullable=True),
        ]
    ),
)


# ---------------------------------------------------------------------------
# 公开映射 / 工具
# ---------------------------------------------------------------------------


REGISTRY: dict[str, TableSchema] = {
    KLINE_DAILY_QFQ.name: KLINE_DAILY_QFQ,
    STOCK_BASIC.name: STOCK_BASIC,
    FINANCIAL_REPORT.name: FINANCIAL_REPORT,
    NORTH_MONEY.name: NORTH_MONEY,
    DRAGON_TIGER.name: DRAGON_TIGER,
    TRADING_CALENDAR.name: TRADING_CALENDAR,
    SIGNALS.name: SIGNALS,
}


def get_schema(name: str) -> TableSchema:
    if name not in REGISTRY:
        raise StorageError(f"unknown schema: {name}")
    return REGISTRY[name]


def cast_to_schema(df: pd.DataFrame, schema: TableSchema) -> pa.Table:
    """对齐列顺序、类型，并对缺失列与多余列分别报错/丢弃。

    - 缺失必填列 → ``StorageError``
    - 数据多出的列 → 静默丢弃
    - dtype 不匹配 → 由 pyarrow 通过 ``Table.cast`` 强制转换；失败抛 ``StorageError``
    """
    expected_cols = schema.columns
    missing = [c for c in expected_cols if c not in df.columns]
    if missing:
        raise StorageError(
            f"{schema.name} 写入数据缺少列: {missing} (got {list(df.columns)})"
        )
    df = df.loc[:, expected_cols].copy()
    try:
        table = pa.Table.from_pandas(df, schema=schema.schema, preserve_index=False)
    except (pa.ArrowInvalid, pa.ArrowTypeError) as exc:
        raise StorageError(f"{schema.name} schema 不匹配: {exc}") from exc
    return table


__all__ = [
    "DRAGON_TIGER",
    "FINANCIAL_REPORT",
    "KLINE_DAILY_QFQ",
    "NORTH_MONEY",
    "REGISTRY",
    "SIGNALS",
    "STOCK_BASIC",
    "TRADING_CALENDAR",
    "TableSchema",
    "cast_to_schema",
    "factors_daily_schema",
    "get_schema",
]
