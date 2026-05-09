# 数据 Schema 定义

> 各表的物理 schema 定义、示例数据、Parquet 列类型映射。代码中使用 pyarrow schema 强制约束。

---

## 文件清单

每个表一份独立文档：

| Schema 文件 | 对应表 | 状态 |
|---|---|---|
| [kline_daily.md](kline_daily.md) | kline_daily_qfq / kline_daily_raw | 待补 |
| [stock_basic.md](stock_basic.md) | stock_basic | 待补 |
| [financial.md](financial.md) | financial_report | 待补 |
| [factors_daily.md](factors_daily.md) | factors_daily | 待补 |
| [signals.md](signals.md) | signals | 待补 |
| [north_money.md](north_money.md) | north_money | 待补 |
| [dragon_tiger.md](dragon_tiger.md) | dragon_tiger | 待补 |
| [calendar.md](calendar.md) | calendar | 待补 |

字段定义已经在 [`../DATA_DICTIONARY.md`](../DATA_DICTIONARY.md)。本目录的 schema 文档补充：

- pyarrow schema 代码定义
- Parquet 文件物理布局（分区策略、压缩）
- 示例数据（前 5 行）
- 索引/排序约定

---

## pyarrow schema 模板

```python
import pyarrow as pa

KLINE_DAILY_SCHEMA = pa.schema([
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
])
```

所有 schema 集中在 `src/data/schemas.py`，写入前调用 `df = df.astype(schema_to_dtypes(SCHEMA))` 强制类型一致。

---

## Parquet 物理约定

- **压缩**：默认 `snappy`（速度+压缩比平衡）
- **行组大小**：100,000 行
- **分区**：大表按 `date` 分区，路径形如 `kline_daily_qfq/year=2026/month=05/data.parquet`
- **统计信息**：写入时启用列统计（min/max/null count），加速 DuckDB 谓词下推

---

> 本目录的具体 schema 文件在 v0.1.0 数据底座阶段同步产出。
