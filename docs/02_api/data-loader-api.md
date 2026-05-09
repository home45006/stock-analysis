# Data Loader API 接口契约

> L2 数据存储层对上层模块暴露的统一访问接口。任何上层模块（指标、策略、回测、Dashboard）禁止直接读取 Parquet 文件，必须通过本模块。

模块路径：`src/data/loader.py`

---

## 设计原则

1. **唯一入口**：所有数据访问走这里，方便切换底层存储
2. **只读**：loader 不提供任何写入方法（写入由 `updater.py` 负责）
3. **类型安全**：所有方法签名带 type hint，配合 mypy 检查
4. **失败显式**：找不到数据返回空 DataFrame 而不是 None；致命错误抛 `DataLoaderError`
5. **不缓存**：依赖 DuckDB 自身的查询性能；上层如需缓存自行处理（避免双重缓存导致的数据陈旧）

---

## 公开接口

### `get_kline(codes, start, end, adjust='qfq', fields=None) -> pd.DataFrame`

获取日线行情。

**参数**：

| 参数 | 类型 | 必填 | 默认 | 说明 |
|---|---|---|---|---|
| codes | `str \| list[str]` | 是 | — | 单只股票代码或代码列表，如 `'600519'` 或 `['600519', '000001']` |
| start | `str \| date` | 是 | — | 起始日期，如 `'2025-01-01'` |
| end | `str \| date` | 是 | — | 结束日期（含），如 `'2025-12-31'` |
| adjust | `Literal['qfq','hfq','none']` | 否 | `'qfq'` | 复权类型：前复权/后复权/不复权 |
| fields | `list[str] \| None` | 否 | `None` | 指定字段子集，None 表示全部 |

**返回**：DataFrame，列固定为 `[date, code, open, high, low, close, volume, amount, turnover, is_trading]`，按 `(date, code)` 排序。

**示例**：
```python
df = loader.get_kline(
    codes=['600519', '000001'],
    start='2025-01-01',
    end='2025-12-31',
)
```

**错误**：
- `codes` 中存在未知股票 → 该股票不出现在结果中，warning 日志
- `start > end` → 抛 `ValueError`
- 数据完全缺失 → 返回空 DataFrame（不抛错）

---

### `get_factors(date, codes=None, factor_names=None) -> pd.DataFrame`

获取截面因子。

**参数**：

| 参数 | 类型 | 必填 | 默认 | 说明 |
|---|---|---|---|---|
| date | `str \| date` | 是 | — | 截面日期 |
| codes | `list[str] \| None` | 否 | `None` | 股票范围，None 表示全市场 |
| factor_names | `list[str] \| None` | 否 | `None` | 因子子集，None 表示全部 |

**返回**：DataFrame，索引为 `code`，列为各因子名（如 `tech_ma5`, `fund_pe_pct_ind`）。

**示例**：
```python
df = loader.get_factors(
    date='2026-05-09',
    factor_names=['tech_rsi14', 'tech_ma5_ma20_ratio'],
)
```

---

### `get_factors_panel(start, end, codes=None, factor_names=None) -> pd.DataFrame`

获取因子时序面板（多日 × 多股票 × 多因子）。

**返回**：长表 DataFrame，列为 `[date, code, factor_name, value]`；调用方用 pivot 重塑。

---

### `get_universe(date, only_tradable=True) -> list[str]`

获取指定日期的可交易股票池。

**参数**：
- `only_tradable=True`：剔除停牌、ST、新上市不足 60 天

**返回**：股票代码列表。

---

### `get_calendar(start, end) -> list[date]`

获取指定区间的交易日列表（已剔除周末与节假日）。

---

### `get_financial(codes, period=None, as_of=None) -> pd.DataFrame`

获取财务报表数据。

**参数**：
- `period`：报告期，如 `'2025Q3'`，None 表示所有报告期
- `as_of`：截止披露日期，用于回测时避免未来函数。例如 `as_of='2025-10-15'` 只返回该日期之前已披露的数据

**返回**：DataFrame，含财务三表关键字段，详见 `DATA_DICTIONARY.md`。

---

### `query(sql, params=None) -> pd.DataFrame`

透传到 DuckDB 的 SQL 查询接口，作为复杂查询的逃生舱。

**约束**：
- 仅支持 `SELECT`，禁止 `INSERT/UPDATE/DELETE`
- SQL 注入防护：参数化通过 `params` 字典传入，不允许字符串拼接

**示例**：
```python
df = loader.query(
    "SELECT code, close FROM kline_daily_qfq WHERE date = ? ORDER BY close DESC LIMIT 10",
    params={'date': '2026-05-09'},
)
```

---

## 异常类型

```python
class DataLoaderError(Exception):
    """数据加载基类异常"""

class DataNotFoundError(DataLoaderError):
    """数据完全缺失（罕见，通常返回空 DataFrame 而非抛异常）"""

class DataIntegrityError(DataLoaderError):
    """数据完整性问题（如 schema 不匹配）"""
```

---

## 性能指标

| 操作 | 目标延迟 |
|---|---|
| 单只股票 1 年日线 | < 100 ms |
| 全市场单日截面 | < 200 ms |
| 全市场 1 年因子面板（10 列） | < 2 s |
| 复杂自定义 SQL | 看具体查询 |

---

## 版本兼容

接口签名变更需要 minor 版本升级；任何字段含义变更需要 major 版本升级。删除字段必须经过 `Deprecated` → `Removed` 两个版本。
